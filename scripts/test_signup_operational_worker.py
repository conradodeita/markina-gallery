import pytest

from scripts.signup_operational_inventory import WORKER_IMAGE, WORKER_NAME
from scripts.signup_operational_worker import SignupWorkerHandoff


@pytest.mark.parametrize("candidate_image", [WORKER_IMAGE, "sha256:" + "e" * 64])
def test_worker_handoff_never_runs_both_consumers_and_preserves_rollback(candidate_image):
    original, candidate = "a" * 64, "b" * 64
    states = {original: {"Id": original, "Image": WORKER_IMAGE, "Name": "/" + WORKER_NAME,
                         "State": {"Running": True}}}
    actions = []

    def create(name, body):
        states[candidate] = {"Id": candidate, "Image": body["Image"], "Name": "/" + name,
                             "State": {"Running": False}}
        return candidate

    def drain(identity):
        actions.append(("drain", identity))
        states[identity]["State"]["Running"] = False

    def docker(command, identity, *args):
        if command == "rename":
            assert all(item["Name"] != "/" + args[0] for item in states.values())
            states[identity]["Name"] = "/" + args[0]
        else:
            assert command == "start"
            assert not any(item["State"]["Running"] for item in states.values())
            actions.append(("start", identity))
            states[identity]["State"]["Running"] = True

    worker = SignupWorkerHandoff(original, "c" * 64, inspect=states.__getitem__, docker=docker,
                                 create=create, drain=drain, guard=lambda: None, journal=lambda *_args: None,
                                 candidate_image=candidate_image)
    worker.replace({"Image": candidate_image})
    assert states[candidate]["Name"] == "/" + WORKER_NAME
    worker.restore()
    assert states[original]["Name"] == "/" + WORKER_NAME
    assert states[candidate]["Name"] == "/" + worker.pending
    assert actions == [("drain", original), ("start", candidate), ("drain", candidate), ("start", original)]
