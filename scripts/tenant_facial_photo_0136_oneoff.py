"""Identity-bound backup/DDL processes, isolated in the approved DB namespace."""

import json

from scripts.tenant_facial_photo_0136_contract import FINAL, HEX, MARKER, START, require
from scripts.tenant_facial_photo_0136_inventory import schema

APPLY_CODE = """import json,os,sys
private=json.load(sys.stdin)
os.environ['DATABASE_URL']=private['database_url']
from scripts.tenant_facial_photo_0136_migration import run
result=run(private['database_url'],'/app')
print(json.dumps(result,sort_keys=True))
"""


def body(kind, image, database, fingerprint):
    from scripts.login_photo_release_oneoff import command_body

    require(kind in {"backup", "migration"}, "oneoff_kind_invalid")
    result = command_body(kind, image, database, fingerprint)
    result["Labels"] = {MARKER: fingerprint, MARKER + ".kind": kind}
    if kind == "migration":
        result["Cmd"] = ["-B", "-c", APPLY_CODE]
    return result


def oneoff(runtime, journal, kind, image, private, database):
    from scripts.login_photo_release_oneoff import owned

    runtime.check()
    name = f"pyp-facial-photo-0136-{kind}-{journal.fingerprint[:16]}"
    require(not any(item["Name"] == "/" + name for item in runtime.items().values()), "oneoff_name_occupied")
    command = body(kind, image, database["Id"], journal.fingerprint)
    journal.record(kind + "_create_intent", {"name": name, "image": image})
    cid = runtime.create(name, command)
    journal.record(kind + "_identified", cid)
    require(owned(runtime.inspect, cid, name, command)["Status"] == "created", "oneoff_state_invalid")
    runtime.check()
    journal.record(kind + "_start_intent", cid)
    output = runtime.run("start", "--attach", "--interactive", cid, data=private,
                         timeout=1800 if kind == "backup" else 90)
    state = owned(runtime.inspect, cid, name, command)
    require(state["Status"] == "exited" and state["ExitCode"] == 0 and not state["Running"], "oneoff_failed")
    result = json.loads(output)
    if kind == "backup":
        require(set(result) == {"snapshot_id", "archive_sha256", "archive_size_bytes", "validated_at"}
                and all(isinstance(result[key], str) and HEX.fullmatch(result[key])
                        for key in ("snapshot_id", "archive_sha256"))
                and type(result["archive_size_bytes"]) is int and result["archive_size_bytes"] > 0
                and isinstance(result["validated_at"], str) and result["validated_at"]
                and schema(runtime.run, database) == START, "backup_unverified")
    else:
        require(result == {"schema": FINAL} and schema(runtime.run, database) == FINAL, "migration_unverified")
    journal.record(kind + "_verified", result)
    runtime.check()
    # Only the positively identified, exited one-shot object is removed; data/backups remain.
    owned(runtime.inspect, cid, name, command)
    journal.record(kind + "_cleanup_intent", cid)
    runtime.run("rm", cid)
    journal.record(kind + "_cleaned", cid)
    return result
