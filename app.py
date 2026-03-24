import os
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from zowe_apiml_onboarding_enabler_python.registration import PythonEnabler


def env_flag(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class JobSummary(BaseModel):
    job_name: str | None = Field(default=None, alias="jobname")
    job_id: str | None = Field(default=None, alias="jobid")
    owner: str | None = None
    status: str | None = None
    job_type: str | None = Field(default=None, alias="type")
    return_code: str | None = Field(default=None, alias="retcode")
    subsystem: str | None = Field(default=None, alias="subsystem")
    model_config = {"populate_by_name": True}


class JobsResponse(BaseModel):
    owner: str
    jobs: list[JobSummary]


class JobsRequest(BaseModel):
    username: str
    password: str
    owner: str
    prefix: str | None = None


class ZoweApiMlClient:
    def __init__(self) -> None:
        self.gateway_url = os.getenv("ZOWE_GATEWAY_URL", "https://localhost:7554").rstrip("/")
        self.verify_tls = env_flag("ZOWE_VERIFY_TLS", False)
        # This route is inferred from API ML routing docs plus the static ibmzosmf service id.
        self.jobs_url = f"{self.gateway_url}/ibmzosmf/api/v1/restjobs/jobs"
        self.login_url = f"{self.gateway_url}/gateway/api/v1/auth/login"

    async def list_jobs(
        self,
        username: str,
        password: str,
        owner: str,
        prefix: str | None = None,
    ) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(verify=self.verify_tls, timeout=30.0) as client:
            login_response = await client.post(
                self.login_url,
                json={"username": username, "password": password},
            )
            if login_response.status_code != 204:
                raise HTTPException(
                    status_code=login_response.status_code,
                    detail="API ML login failed.",
                )

            token = client.cookies.get("apimlAuthenticationToken")
            headers = {"Authorization": f"Bearer {token}"} if token else {}
            params = {"owner": owner}
            if prefix:
                params["prefix"] = prefix

            jobs_response = await client.get(
                self.jobs_url,
                params=params,
                headers=headers,
            )
            jobs_response.raise_for_status()
            payload = jobs_response.json()
            if not isinstance(payload, list):
                raise HTTPException(
                    status_code=502,
                    detail="Unexpected jobs payload returned by z/OSMF.",
                )
            return payload


zowe_client = ZoweApiMlClient()
enabler: PythonEnabler | None = None


@asynccontextmanager
async def lifespan(_: FastAPI):
    global enabler
    enabler = PythonEnabler(config_file="config/service-configuration.yml")
    enabler.register()
    try:
        yield
    finally:
        if enabler is not None:
            enabler.unregister()


app = FastAPI(
    title="Zowe API ML Job Viewer",
    description="Simple Python service that registers with API ML and lists z/OS jobs for a user.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/", response_class=HTMLResponse)
async def index() -> str:
    return """
    <!doctype html>
    <html lang="en">
      <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Zowe Jobs</title>
        <style>
          body { font-family: sans-serif; margin: 2rem; max-width: 960px; }
          form { display: grid; gap: 0.75rem; max-width: 420px; }
          input, button { padding: 0.6rem; font-size: 1rem; }
          table { border-collapse: collapse; width: 100%; margin-top: 1.5rem; }
          th, td { border: 1px solid #ddd; padding: 0.6rem; text-align: left; }
          th { background: #f5f5f5; }
          .error { color: #b00020; margin-top: 1rem; }
        </style>
      </head>
      <body>
        <h1>Zowe Job Viewer</h1>
        <p>Enter API ML credentials and a z/OS owner ID to list jobs through the API Gateway.</p>
        <form id="jobs-form">
          <input id="username" name="username" placeholder="Username" required>
          <input id="password" name="password" placeholder="Password" type="password" required>
          <input id="owner" name="owner" placeholder="Owner (for example IBMUSER)" required>
          <input id="prefix" name="prefix" placeholder="Optional job name prefix">
          <button type="submit">Load Jobs</button>
        </form>
        <div id="error" class="error"></div>
        <table id="jobs-table" hidden>
          <thead>
            <tr>
              <th>Job Name</th>
              <th>Job ID</th>
              <th>Owner</th>
              <th>Status</th>
              <th>Return Code</th>
              <th>Type</th>
            </tr>
          </thead>
          <tbody></tbody>
        </table>
        <script>
          const form = document.getElementById("jobs-form");
          const error = document.getElementById("error");
          const table = document.getElementById("jobs-table");
          const tbody = table.querySelector("tbody");

          form.addEventListener("submit", async (event) => {
            event.preventDefault();
            error.textContent = "";
            table.hidden = true;
            tbody.innerHTML = "";

            const username = document.getElementById("username").value;
            const password = document.getElementById("password").value;
            const owner = document.getElementById("owner").value;
            const prefix = document.getElementById("prefix").value;

            const response = await fetch("/api/jobs", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ username, password, owner, prefix: prefix || null })
            });
            const data = await response.json();

            if (!response.ok) {
              error.textContent = data.detail || "Request failed.";
              return;
            }

            for (const job of data.jobs) {
              const row = document.createElement("tr");
              const jobName = job.jobname ?? job.job_name ?? "";
              const jobId = job.jobid ?? job.job_id ?? "";
              const retcode = job.retcode ?? job.return_code ?? "";
              const jobType = job.type ?? job.job_type ?? "";
              row.innerHTML = `
                <td>${jobName}</td>
                <td>${jobId}</td>
                <td>${job.owner ?? ""}</td>
                <td>${job.status ?? ""}</td>
                <td>${retcode}</td>
                <td>${jobType}</td>
              `;
              tbody.appendChild(row);
            }

            table.hidden = false;
          });
        </script>
      </body>
    </html>
    """


@app.get("/application/health")
async def health() -> dict[str, str]:
    return {"status": "UP"}


@app.get("/application/info")
async def info() -> dict[str, str]:
    return {
        "name": "Zowe API ML Job Viewer",
        "version": "1.0.0",
    }


@app.post("/api/jobs", response_model=JobsResponse)
async def list_jobs(request: JobsRequest) -> JobsResponse:
    try:
        jobs = await zowe_client.list_jobs(
            username=request.username,
            password=request.password,
            owner=request.owner,
            prefix=request.prefix,
        )
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text or "z/OSMF request failed."
        raise HTTPException(status_code=exc.response.status_code, detail=detail) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return JobsResponse(owner=request.owner, jobs=[JobSummary.model_validate(job) for job in jobs])
