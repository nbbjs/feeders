import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=os.environ.get("FEEDERS_HOST", "0.0.0.0"),
        port=int(os.environ.get("FEEDERS_PORT", "8388")),
        proxy_headers=False,
        log_level="info",
    )
