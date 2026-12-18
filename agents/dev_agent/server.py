import uvicorn
from agents.dev_agent.app import app


def main() -> None:
    uvicorn.run("agents.dev_agent.app:app", host="0.0.0.0", port=8001, reload=False)


if __name__ == "__main__":
    main()