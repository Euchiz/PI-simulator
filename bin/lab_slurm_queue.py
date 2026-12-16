"""Read the current user’s local scheduler queue for the private portal."""
import datetime
import os
import re
import subprocess

from lab_slurm_attribution import TAG, agents_for

REASONS = set("""Priority Resources Dependency DependencyNeverSatisfied JobArrayTaskLimit
JobHeldAdmin JobHeldUser ReqNodeNotAvail Reservation PartitionDown PartitionInactive
PartitionNodeLimit PartitionTimeLimit BeginTime Licenses BadConstraints NodeDown
FrontEndDown Cleaning Prolog AssociationJobLimit AssociationResourceLimit
AssociationTimeLimit InvalidAccount InvalidQOS QOSNotAllowed PartitionConfig
WaitingForScheduling SystemFailure Maintenance None""".split())
# These Slurm reason families describe quotas and include no scheduler free text.
QUOTA = re.compile(r"(?:QOS|Assoc)(?:Grp|Max|Min)(?:Cpu|CPU|Mem|Node|Jobs|SubmitJob|GRES|Wall|TRES|BB|Energy|Billing|License)[A-Za-z0-9]*Limit\Z")

def collect(timeout=18):
    sep = "\x1f"
    fields = sep.join(("%i", "%T", "%M", "%l", "%r", "%P", "%F", "%V", "%k", "%j"))
    result = subprocess.run(["squeue","--local","--me","--array","--noheader",f"--format={fields}"],
                            check=True, capture_output=True, text=True, timeout=timeout,
                            env=dict({k:v for k,v in os.environ.items() if not k.startswith("SQUEUE_")}, TZ="UTC", SLURM_TIME_FORMAT="standard"))
    jobs = []
    untagged = {}
    for line in result.stdout.split("\n"):
        if not line:
            continue
        job, state, elapsed, limit, reason, partition, parent, stamp, comment, name = line.split(sep, 9)
        if not re.fullmatch(r"[0-9][0-9_+.\-]*",job): raise ValueError("Unexpected Slurm job ID")
        reason = reason.split(",",1)[0]
        reason = reason if reason in REASONS or QUOTA.fullmatch(reason) else "Other"
        tag = TAG.fullmatch(comment)
        if not tag:
            untagged[job] = (parent, stamp)
        jobs.append(dict(id=job,agent=tag[1] if tag else "",name=name,partition=partition,state=state,elapsed=elapsed,limit=limit,reason=reason if state=="PENDING" else ""))
    labels = agents_for(set(untagged.values()))
    for row in jobs:
        if row["id"] in untagged:
            row["agent"] = labels.get(untagged[row["id"]], "")
    jobs.sort(key=lambda j:(j["state"]!="RUNNING", [int(n) for n in re.findall(r"\d+",j["id"])]))
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"), jobs
