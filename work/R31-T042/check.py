
import json
import os
import platform
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# --------------------------------------------------
# 1. Assignment directories and configuration
# --------------------------------------------------

EVIDENCE_DIR = Path(__file__).resolve().parent

INPUTS_DIR = EVIDENCE_DIR / "inputs"
EXPECTED_DIR = EVIDENCE_DIR / "expected"
ACTUAL_DIR = EVIDENCE_DIR / "actual"

for directory in (INPUTS_DIR, EXPECTED_DIR, ACTUAL_DIR):
    directory.mkdir(parents=True, exist_ok=True)

AUTHOR_NAME = "Course Student"
AUTHOR_EMAIL = "student@example.invalid"

INPUT_SPEC = {
    "branch": "main",
    "author": AUTHOR_NAME,
    "email": AUTHOR_EMAIL,
    "commits": [
        {
            "id": "A",
            "message": "A: add notes",
            "files": {"notes.txt": "alpha\n"}
        },
        {
            "id": "B",
            "message": "B: append beta",
            "files": {"notes.txt": "alpha\nbeta\n"}
        },
        {
            "id": "C",
            "message": "C: add todo",
            "files": {
                "notes.txt": "alpha\nbeta\n",
                "todo.txt": "one\n"
            }
        }
    ],
    "topic_branch_points_to": "B"
}

EXPECTED = {
    "initial_state": {
        "head": "ref: refs/heads/main",
        "index_exists": False,
        "main_branch_exists": False
    },
    "commit_count": 3,
    "commit_order": ["A", "B", "C"],
    "branch_positions": {
        "main": "C",
        "topic": "B"
    },
    "commit_parents": {
        "A": [],
        "B": ["A"],
        "C": ["B"]
    },
    "current_branch": "main",
    "files_at_commits": {
        "A:notes.txt": "alpha\n",
        "B:notes.txt": "alpha\nbeta\n",
        "C:notes.txt": "alpha\nbeta\n",
        "C:todo.txt": "one\n"
    },
    "author": AUTHOR_NAME,
    "email": AUTHOR_EMAIL,
    "tracked_files": ["notes.txt", "todo.txt"],
    "final_working_tree_clean": True
}


# --------------------------------------------------
# 2. Save experiment inputs and expected results
# --------------------------------------------------

def save_json(path, data):
    path.write_text(
        json.dumps(data, indent=4) + "\n",
        encoding="utf-8"
    )


save_json(INPUTS_DIR / "experiment.json", INPUT_SPEC)

save_json(
    EXPECTED_DIR / "expected-results.json",
    EXPECTED
)


# --------------------------------------------------
# 3. Automated Git tests
# --------------------------------------------------

class GitInternalsTests(unittest.TestCase):

    repo = None
    env = None
    initial_state = {}
    commits = {}

    @classmethod
    def git(cls, *args):
        result = subprocess.run(
            ["git", *args],
            cwd=cls.repo,
            env=cls.env,
            capture_output=True,
            text=True,
            check=True
        )

        return result.stdout.strip()

    def test_initial_repository_state(self):

        self.assertEqual(
            self.initial_state["head"],
            "ref: refs/heads/main"
        )

        self.assertTrue(self.initial_state["objects_exists"])
        self.assertTrue(self.initial_state["refs_exists"])

        self.assertFalse(self.initial_state["index_exists"])
        self.assertFalse(self.initial_state["main_branch_exists"])

        self.assertEqual(
            self.initial_state["working_tree_status"],
            ""
        )

    def test_three_commits_exist(self):

        count = int(
            self.git("rev-list", "--count", "main")
        )

        self.assertEqual(count, 3)

        messages = self.git(
            "log", "--format=%s", "main"
        ).splitlines()

        expected_messages = [
            "C: add todo",
            "B: append beta",
            "A: add notes"
        ]

        self.assertEqual(messages, expected_messages)

    def test_commit_parent_relationships(self):

        commit_a = self.commits["A"]
        commit_b = self.commits["B"]
        commit_c = self.commits["C"]

        parents_a = self.git(
            "rev-list", "--parents", "-n", "1", commit_a
        ).split()[1:]

        parents_b = self.git(
            "rev-list", "--parents", "-n", "1", commit_b
        ).split()[1:]

        parents_c = self.git(
            "rev-list", "--parents", "-n", "1", commit_c
        ).split()[1:]

        self.assertEqual(parents_a, [])
        self.assertEqual(parents_b, [commit_a])
        self.assertEqual(parents_c, [commit_b])

    def test_branch_references(self):

        main_ref = self.git(
            "rev-parse", "refs/heads/main"
        )

        topic_ref = self.git(
            "rev-parse", "refs/heads/topic"
        )

        current_branch = self.git(
            "branch", "--show-current"
        )

        head_target = self.git(
            "symbolic-ref", "HEAD"
        )

        self.assertEqual(main_ref, self.commits["C"])
        self.assertEqual(topic_ref, self.commits["B"])

        self.assertEqual(current_branch, "main")

        self.assertEqual(
            head_target,
            "refs/heads/main"
        )

    def test_file_contents_at_each_commit(self):

        commit_a = self.commits["A"]
        commit_b = self.commits["B"]
        commit_c = self.commits["C"]

        notes_a = self.git(
            "show", f"{commit_a}:notes.txt"
        )

        notes_b = self.git(
            "show", f"{commit_b}:notes.txt"
        )

        notes_c = self.git(
            "show", f"{commit_c}:notes.txt"
        )

        todo_c = self.git(
            "show", f"{commit_c}:todo.txt"
        )

        self.assertEqual(notes_a, "alpha")
        self.assertEqual(notes_b, "alpha\nbeta")
        self.assertEqual(notes_c, "alpha\nbeta")
        self.assertEqual(todo_c, "one")

    def test_commit_author_identity(self):

        for commit_id in self.commits.values():

            author = self.git(
                "show",
                "-s",
                "--format=%an%x09%ae",
                commit_id
            )

            self.assertEqual(
                author,
                f"{AUTHOR_NAME}\t{AUTHOR_EMAIL}"
            )

    def test_final_working_tree_is_clean(self):

        status = self.git("status", "--porcelain")

        self.assertEqual(status, "")

    def test_index_contains_committed_files(self):

        tracked_files = self.git("ls-files").splitlines()

        self.assertEqual(
            tracked_files,
            ["notes.txt", "todo.txt"]
        )

        index_path = self.repo / ".git" / "index"

        self.assertTrue(index_path.exists())


# --------------------------------------------------
# 4. Collect actual experiment results
# --------------------------------------------------

def collect_actual_results():

    cls = GitInternalsTests

    def git(*args):
        return cls.git(*args)

    actual = {
        "initial_state": cls.initial_state,

        "commit_ids": cls.commits,

        "commit_parents": {
            name: git(
                "rev-list",
                "--parents",
                "-n",
                "1",
                commit_id
            ).split()[1:]

            for name, commit_id in cls.commits.items()
        },

        "branches": {
            "main": git("rev-parse", "refs/heads/main"),
            "topic": git("rev-parse", "refs/heads/topic")
        },

        "current_branch": git("branch", "--show-current"),

        "commit_count": int(
            git("rev-list", "--count", "main")
        ),

        "tracked_files": git("ls-files").splitlines(),

        "final_working_tree_status": git(
            "status", "--porcelain"
        ),

        "authors": {
            name: git(
                "show",
                "-s",
                "--format=%an%x09%ae",
                commit_id
            )

            for name, commit_id in cls.commits.items()
        }
    }

    return actual


# --------------------------------------------------
# 5. Main function and evidence generation
# --------------------------------------------------

def main():

    temp_context = None
    exit_code = 0

    try:

        # Check Git installation.
        git_version = subprocess.run(
            ["git", "--version"],
            capture_output=True,
            text=True,
            check=True
        ).stdout.strip()

        versions = (
            f"Python: {platform.python_version()}\n"
            f"Platform: {platform.platform()}\n"
            f"{git_version}\n"
        )

        (ACTUAL_DIR / "tool-versions.txt").write_text(
            versions,
            encoding="utf-8"
        )

        # Create a temporary repository.
        temp_context = tempfile.TemporaryDirectory(
            prefix="R31-T042-"
        )

        cls = GitInternalsTests

        cls.repo = Path(temp_context.name)

        cls.env = os.environ.copy()

        # Use the specified identity without relying on
        # the user's global Git configuration.
        cls.env["GIT_CONFIG_NOSYSTEM"] = "1"
        cls.env["GIT_CONFIG_GLOBAL"] = os.devnull
        cls.env["GIT_TERMINAL_PROMPT"] = "0"

        cls.env["GIT_AUTHOR_NAME"] = AUTHOR_NAME
        cls.env["GIT_AUTHOR_EMAIL"] = AUTHOR_EMAIL
        cls.env["GIT_COMMITTER_NAME"] = AUTHOR_NAME
        cls.env["GIT_COMMITTER_EMAIL"] = AUTHOR_EMAIL

        # Initialize the repository.
        subprocess.run(
            ["git", "init", "-b", "main"],
            cwd=cls.repo,
            env=cls.env,
            capture_output=True,
            text=True,
            check=True
        )

        cls.git("config", "user.name", AUTHOR_NAME)
        cls.git("config", "user.email", AUTHOR_EMAIL)
        cls.git("config", "commit.gpgsign", "false")

        # Capture the initial state before the first commit.
        git_dir = cls.repo / ".git"

        cls.initial_state = {
            "head": (git_dir / "HEAD").read_text().strip(),

            "objects_exists": (git_dir / "objects").is_dir(),

            "refs_exists": (git_dir / "refs").is_dir(),

            "index_exists": (git_dir / "index").exists(),

            "main_branch_exists": (
                git_dir / "refs" / "heads" / "main"
            ).exists(),

            "working_tree_status": cls.git(
                "status", "--porcelain"
            )
        }

        # Commit A.
        (cls.repo / "notes.txt").write_text(
            "alpha\n",
            encoding="utf-8"
        )

        cls.git("add", "notes.txt")
        cls.git("commit", "-m", "A: add notes")

        commit_a = cls.git("rev-parse", "HEAD")

        # Commit B.
        (cls.repo / "notes.txt").write_text(
            "alpha\nbeta\n",
            encoding="utf-8"
        )

        cls.git("add", "notes.txt")
        cls.git("commit", "-m", "B: append beta")

        commit_b = cls.git("rev-parse", "HEAD")

        # Create topic at Commit B.
        cls.git("branch", "topic")

        # Commit C.
        (cls.repo / "todo.txt").write_text(
            "one\n",
            encoding="utf-8"
        )

        cls.git("add", "todo.txt")
        cls.git("commit", "-m", "C: add todo")

        commit_c = cls.git("rev-parse", "HEAD")

        cls.commits = {
            "A": commit_a,
            "B": commit_b,
            "C": commit_c
        }

        # Run all automated tests.
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(
            GitInternalsTests
        )

        runner = unittest.TextTestRunner(
            verbosity=2
        )

        result = runner.run(suite)

        # Collect and save evidence BEFORE deleting
        # the temporary repository.
        actual = collect_actual_results()

        save_json(
            ACTUAL_DIR / "actual-results.json",
            actual
        )

        # Save a machine-readable test summary.
        summary = {
            "tests_run": result.testsRun,
            "tests_passed": (
                result.testsRun
                - len(result.failures)
                - len(result.errors)
            ),
            "failures": len(result.failures),
            "errors": len(result.errors),
            "successful": result.wasSuccessful()
        }

        save_json(
            ACTUAL_DIR / "test-summary.json",
            summary
        )

        print("\n--------------------------------")
        print("ASSIGNMENT TEST SUMMARY")
        print("--------------------------------")

        print("Tests run:", summary["tests_run"])
        print("Tests passed:", summary["tests_passed"])
        print("Tests failed:", summary["failures"])
        print("Errors:", summary["errors"])

        print("\nEvidence saved in:")
        print(EVIDENCE_DIR)

        if not result.wasSuccessful():
            exit_code = 1

    except Exception as error:

        print("\nERROR:", error)
        exit_code = 1

    finally:

        # Delete the temporary repository only after
        # all tests and evidence collection are complete.
        if temp_context is not None:
            temp_context.cleanup()

    return exit_code


# --------------------------------------------------
# 6. Run the program
# --------------------------------------------------

if __name__ == "__main__":
    sys.exit(main())
