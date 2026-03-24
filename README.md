# Zowe API ML Python Job Viewer

This is a small FastAPI application that:

- registers itself with Zowe API Mediation Layer by using the Python onboarding enabler
- authenticates a user against the API ML gateway
- calls the onboarded z/OSMF service to list jobs for a requested owner

The implementation follows the Zowe onboarding guidance for Python services:

- [Onboarding a Python based REST API service](https://docs.zowe.org/stable/extend/extend-apiml/onboard-python-enabler/)

For the onboarding dependency, the current PyPI package is:

- `zowe-apiml-onboarding-enabler-python`

It also relies on two Zowe behaviors documented elsewhere:

- API ML login is performed at `/gateway/api/v1/auth/login`
- z/OSMF is statically onboarded under the `ibmzosmf` service ID

From those docs, this sample calls the jobs endpoint through API ML at:

- `https://<gateway-host>:<gateway-port>/ibmzosmf/api/v1/restjobs/jobs`

That path is an inference from the API ML routing rules plus the `ibmzosmf` service ID.

## Files

- `/config/service-configuration.yml` contains the API ML registration metadata
- `app.py` contains the FastAPI app and the z/OSMF jobs client

## Prerequisites

You need:

- Python 3.12+
- access to a running Zowe API ML gateway
- access to the Discovery Service with certificates configured in `ssl/`
- a z/OS user that can list jobs through z/OSMF

## Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Configure

Update `/config/service-configuration.yml` for your environment:

- set the Discovery Service host and port under `eureka`
- set the instance URLs under `instance`
- point the `ssl` paths at the client certificate, key, and CA files trusted by API ML

Set these runtime environment variables as needed:

```bash
export ZOWE_GATEWAY_URL="https://your-gateway-host:7554"
export ZOWE_VERIFY_TLS="false"
```

Use `ZOWE_VERIFY_TLS=true` when your gateway certificate is trusted by your machine.

## Run

```bash
uvicorn app:app --host 0.0.0.0 --port 8000 --ssl-keyfile ssl/localhost.keystore.key --ssl-certfile ssl/localhost.keystore.cer
```

Then open:

- `https://localhost:8000/`

Enter:

- your API ML username
- your API ML password
- the owner whose jobs you want to list
- an optional job name prefix

The page calls:

- `POST /api/jobs`

## Notes

- The sample keeps the UI minimal and returns the raw job summary fields most users expect: job name, job ID, owner, status, return code, and type.
- This sample still passes credentials from the browser to the backend to keep the example small. For production use, front the app with proper session handling and avoid handling raw passwords in the application at all.
