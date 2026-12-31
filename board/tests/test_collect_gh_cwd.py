"""gh は、プロジェクトのフォルダで動かす(フォルダごとに GitHub のアカウントが違うため、repo の指定があっても)。"""
import collect


def _spy(calls: list):
    def runner(args, cwd):
        calls.append((args, cwd))
        return []
    return runner


def test_gh_runs_in_the_project_folder_even_when_the_repo_is_named(tmp_path):
    calls: list = []
    collect.gh_lists({"repo": "owner/name", "path": str(tmp_path)}, runner=_spy(calls), parents=lambda c: {})
    assert [cwd for _, cwd in calls] == [str(tmp_path), str(tmp_path)]
    assert all(args[2:4] == ["-R", "owner/name"] for args, _ in calls)


def test_gh_runs_without_a_folder_when_the_repo_is_named_and_the_folder_is_gone(tmp_path):
    calls: list = []
    collect.gh_lists({"repo": "owner/name", "path": str(tmp_path / "none")}, runner=_spy(calls), parents=lambda c: {})
    assert [cwd for _, cwd in calls] == [None, None]


def test_parents_are_asked_in_the_project_folder(tmp_path):
    calls: list = []

    def runner(args, cwd):
        calls.append(cwd)
        return {}
    collect.gh_parents({"repo": "owner/name", "path": str(tmp_path)}, runner=runner)
    assert calls == [str(tmp_path)]
