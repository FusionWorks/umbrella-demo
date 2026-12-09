# umbrella-api

A tiny HTTP service used by the umbrella deploy pipeline. Pure Node standard
library — no dependencies to install.

## Run

```
npm start           # starts on http://localhost:3000
```

Endpoints:

- `GET /health`  → `{ "status": "ok", "service": "umbrella-api" }`
- `GET /version` → `{ "service": "umbrella-api", "version": "1.0.0" }`
- `GET /sum?n=2,3,5` → `{ "input": [2,3,5], "sum": 10 }`

## Test

```
npm test            # runs the suite via node --test
```

## Deploy

CI deploys the umbrella canister to staging/prod once the suite is green and the
deploy credentials are confirmed.
