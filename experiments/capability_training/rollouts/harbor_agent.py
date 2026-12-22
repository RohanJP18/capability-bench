"""Harbor plugin. Loaded only by the isolated CLI from the staged plugin directory."""

from pathlib import Path

from harbor.agents.base import BaseAgent


class PatchReplay(BaseAgent):
    @staticmethod
    def name() -> str:
        return "patch-replay"

    def version(self) -> str:
        return "1.0.0"

    async def setup(self, environment):
        pass

    async def run(self, instruction, environment, context):
        submission = Path(__file__).resolve().parents[1] / "submission"
        for path in sorted(submission.iterdir()):
            await environment.upload_file(source_path=path, target_path=f"/app/{path.name}")
