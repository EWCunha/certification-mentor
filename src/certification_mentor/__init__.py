def main():
    from dotenv import load_dotenv
    from logging import getLogger, basicConfig
    from toyaikit.tools import Tools
    from agent.agent import Agent
    from state.state import State
    from ingestion.ingestion import ingest
    from monitoring.database import create_database
    from config.config import CONFIG
    from helper.helpers import parse_log_level
    from helper.utils import get_rag

    load_dotenv()

    # parse commands
    CONFIG.parse_commands()

    # logging
    basicConfig(level=parse_log_level(CONFIG.get("logging").get("level")))
    logger = getLogger(__name__)
    logger.debug("Starting certification mentor")

    # ingestion
    documents = ingest()

    # monitoring
    logger.debug("Creating monitoring database")
    logger.debug(create_database())

    # application
    rag = get_rag(
        CONFIG.get("ingestion").get("memory").get("type"),
        logger,
        documents=documents,
    )

    logger.debug("Initializing state")
    state = State(rag)

    logger.debug("Initializing tools")
    tools = Tools()

    logger.debug("Adding tools to tools")
    tools.add_tools(state)

    logger.debug("Initializing agent")
    agent = Agent(rag, tools=tools)

    agent.loop(state)
