from django.core.management.base import BaseCommand, CommandError

from ai.knowledge.exceptions import HelpRetrievalError
from ai.knowledge.retriever import build_help_index


class Command(BaseCommand):
    help = (
        "Build or refresh the help-guide vector index used by the "
        "retrieve_help AI tool."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help=(
                "Rebuild even when the help guide and the embedding "
                "model are unchanged."
            ),
        )

    def handle(self, *args, **options):
        try:
            result = build_help_index(force=options["force"])
        except HelpRetrievalError as exc:
            raise CommandError(str(exc)) from exc

        if result["built"]:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Indexed {result['chunks']} help chunks with "
                    f"{result['model']} at {result['path']}."
                )
            )
        else:
            self.stdout.write(
                f"Help index is already up to date "
                f"({result['chunks']} chunks, {result['model']}). "
                f"Use --force to rebuild."
            )
