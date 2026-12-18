import uvicorn


def main() -> None:
    uvicorn.run("agents.test_agent.app:app", host="0.0.0.0", port=8002, reload=False)


if __name__ == "__main__":
    main()
