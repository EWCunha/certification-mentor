from json import load, dump
from logging import getLogger
from os import remove, replace
from os.path import dirname
from tempfile import NamedTemporaryFile
from copy import deepcopy
from argparse import ArgumentParser
from config.constants import (
    CONFIG_PATH,
    DEFAULT_MEMORY_TYPE,
    DEFAULT_MAX_RESULTS,
    DEFAULT_MAX_QUESTIONS_TO_EVALUATE,
)


class ConfigManager:
    """Configuration class for the application."""

    conf: dict
    _parsed_commands: dict

    def __init__(self, config_path: str = CONFIG_PATH):
        logger = getLogger(__name__)
        logger.info("Loading configuration")
        self.config_path = config_path

        with open(config_path, "r") as f:
            self.conf = load(f)

        self._parsed_commands = {}

    def get(self, key: str):
        return self._parsed_commands.get(key, self.conf.get(key, {}))

    def save(self):
        directory = dirname(self.config_path) or "."
        with NamedTemporaryFile("w", dir=directory, delete=False, suffix=".tmp") as tmp:
            tmp_path = tmp.name
            try:
                dump(self.conf, tmp, indent=4)
                tmp.write("\n")
            except Exception:
                tmp.close()
                remove(tmp_path)
                raise

        replace(tmp_path, self.config_path)
        return self

    def parse_commands(self):
        parser = ArgumentParser(description="CCAR-F practice exam")

        # logging
        parser.add_argument(
            "--log-level",
            type=int,
            choices=range(5),
            help="Override logging.level (0 debug through 4 critical)",
        )

        # ingestion
        parser.add_argument(
            "--ingest",
            action="store_true",
            help="Crawl and store the study pages before the exam",
        )
        parser.add_argument(
            "--no-ingest",
            action="store_true",
            help="Do not crawl and store the study pages before the exam",
        )

        parser.add_argument(
            "--ingest-timeout",
            type=int,
            help="Set the timeout for the ingestion process",
        )
        parser.add_argument(
            "--memory-type",
            choices=["runtime", "persistent", "vector_db"],
            help="Override ingestion.memory.type for this run",
        )
        parser.add_argument(
            "--ingest-success-threshold",
            type=float,
            help="Set the success threshold for the ingestion process (0.0 to 1.0)",
        )

        # model
        parser.add_argument(
            "--model",
            type=str,
            help="Set the model for the process",
        )

        # overwrite
        parser.add_argument(
            "--overwrite",
            action="store_true",
            help="Overwrite the given configuration parameters in the config.json file",
        )

        args = parser.parse_args()

        if args.ingest and args.no_ingest:
            parser.error("Cannot use --ingest and --no-ingest at the same time")

        if args.memory_type == "runtime":
            if args.no_ingest:
                parser.error("Cannot use --memory-type runtime with --no-ingest")

            args.ingest = True

        if args.ingest_success_threshold is not None and (
            args.ingest_success_threshold <= 0.0 or args.ingest_success_threshold > 1.0
        ):
            parser.error("Success threshold must be between 0.0 and 1.0")

        if args.overwrite:
            if args.log_level is not None:
                self.conf["logging"]["level"] = args.log_level

            if args.ingest:
                self.conf["ingestion"]["enabled"] = True
            if args.no_ingest:
                self.conf["ingestion"]["enabled"] = False
            if args.ingest_timeout is not None:
                self.conf["ingestion"]["timeout"] = args.ingest_timeout
            if args.memory_type is not None:
                self.conf["ingestion"]["memory"]["type"] = args.memory_type
            if args.ingest_success_threshold is not None:
                self.conf["ingestion"][
                    "success_threshold"
                ] = args.ingest_success_threshold
            if args.model is not None:
                self.conf["model"]["generation"] = args.model

            self.save()
        else:
            self._parsed_commands = deepcopy(self.conf)

            if args.log_level is not None:
                self._parsed_commands["logging"]["level"] = args.log_level

            if args.ingest:
                self._parsed_commands["ingestion"]["enabled"] = True
            if args.no_ingest:
                self._parsed_commands["ingestion"]["enabled"] = False
            if args.ingest_timeout is not None:
                self._parsed_commands["ingestion"]["timeout"] = args.ingest_timeout
            if args.memory_type is not None:
                self._parsed_commands["ingestion"]["memory"]["type"] = args.memory_type
            if args.ingest_success_threshold is not None:
                self._parsed_commands["ingestion"][
                    "success_threshold"
                ] = args.ingest_success_threshold

            if args.model is not None:
                self._parsed_commands["model"]["generation"] = args.model

    def parse_search_eval_params(self) -> tuple[str, int]:
        parser = ArgumentParser()

        parser.add_argument(
            "--memory-type",
            choices=["runtime", "persistent", "vector_db"],
            default=DEFAULT_MEMORY_TYPE,
            help="The type of memory to use for the evaluation",
        )

        parser.add_argument(
            "--max-results",
            type=int,
            default=DEFAULT_MAX_RESULTS,
            help="The maximum number of results to return for each question",
        )

        args = parser.parse_args()
        return args.memory_type, args.max_results

    def parse_rag_eval_params(self) -> tuple[str, int, str]:
        parser = ArgumentParser()

        parser.add_argument(
            "--memory-type",
            choices=["runtime", "persistent", "vector_db"],
            default=DEFAULT_MEMORY_TYPE,
            help="The type of memory to use for the evaluation",
        )

        parser.add_argument(
            "--max-questions-to-evaluate",
            type=int,
            default=DEFAULT_MAX_QUESTIONS_TO_EVALUATE,
            help="The maximum number of questions to evaluate",
        )

        parser.add_argument(
            "--model",
            type=str,
            help="Set the model for the evaluation process",
        )

        args = parser.parse_args()
        return args.memory_type, args.max_questions_to_evaluate, args.model


CONFIG = ConfigManager()
