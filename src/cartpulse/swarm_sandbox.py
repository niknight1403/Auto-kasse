"""Execute candidate Python checks only in a dedicated local container.

This is defense in depth, not a guarantee against malicious code or container escapes.
Never run generated code on the host. A prebuilt trusted local image is mandatory.
"""
import hashlib
import io
import os
from pathlib import Path,PurePosixPath
import re
import subprocess
import tarfile
import tempfile
import uuid
from .swarm_bundle import replacements

IMAGE="cartpulse-swarm-test:local"
MAX_ARCHIVE=40_000_000
MAX_EXPANDED=80_000_000
TESTS=("tests/test_pilot.py","tests/test_vision.py","tests/test_scale.py","tests/test_catalog_import.py",
       "tests/test_transactions.py","tests/test_stripe_test.py","tests/test_receipts.py",
       "tests/test_intelligence.py","tests/test_enterprise.py","tests/test_commercial.py",
       "tests/test_recovery.py","tests/test_fiscal_audit.py","tests/test_capture.py",
       "tests/test_geometry.py","tests/test_detector.py","tests/test_association.py",
       "tests/test_dataset.py","tests/test_live_fusion.py","tests/test_hardware_diagnostics.py","tests/test_swarm.py","tests/test_swarm_publish.py","tests/test_swarm_review.py","tests/test_swarm_workspace.py","tests/test_swarm_runtime.py")

def materialize(root,archive):
    if len(archive)>MAX_ARCHIVE: raise ValueError("Source archive exceeds limit")
    total=0;seen=set()
    with tarfile.open(fileobj=io.BytesIO(archive),mode="r:") as tf:
        for member in tf:
            p=PurePosixPath(member.name)
            if p.is_absolute() or ".." in p.parts or not p.parts or p in seen:
                raise ValueError("Unsafe source archive path")
            seen.add(p)
            if member.isdir(): continue
            if not member.isfile(): raise ValueError("Source archive contains non-regular file")
            total+=member.size
            if total>MAX_EXPANDED or member.size>MAX_ARCHIVE: raise ValueError("Source archive exceeds limit")
            dest=root.joinpath(*p.parts)
            dest.parent.mkdir(parents=True,exist_ok=True)
            with tf.extractfile(member) as src,dest.open("xb") as dst:
                dst.write(src.read())
            dest.chmod(0o644)

def command(args,timeout):
    env={"PATH":os.environ.get("PATH","/usr/bin:/bin"),"HOME":os.environ.get("HOME","/nonexistent"),"LC_ALL":"C"}
    # Docker uses the locally configured engine, never an arbitrary job-provided host.
    return subprocess.run(["docker",*args],capture_output=True,timeout=timeout,env=env)

def run_container(root,image_id,name):
    return command(["run","--rm","--pull=never","--name",name,"--network","none","--read-only",
        "--cap-drop","ALL","--security-opt","no-new-privileges","--pids-limit","128","--memory","2g","--cpus","2",
        "--user","65534:65534","--tmpfs","/tmp:rw,noexec,nosuid,nodev,size=256m",
        "--mount","type=bind,source="+str(root)+",target=/workspace,readonly","--workdir","/workspace",
        "--env","PYTHONPATH=/workspace/src","--env","PYTHONDONTWRITEBYTECODE=1","--env","HOME=/tmp",
        image_id,"python","-m","pytest","-q","-p","no:cacheprovider",*TESTS],180)

def check_candidate(archive,proposal,checkpoint):
    """Two separate container runs with a fixed test command and a fresh temp filesystem."""
    image=command(["image","inspect","--format","{{.Id}}",IMAGE],10)
    image_id=image.stdout.decode().strip()
    if image.returncode or not re.fullmatch(r"sha256:[a-f0-9]{64}",image_id):
        raise ValueError("Trusted local swarm test image unavailable")
    changes=replacements(proposal)
    reports=[]
    with tempfile.TemporaryDirectory(prefix="cartpulse-candidate-") as tmp:
        root=Path(tmp)/"source";root.mkdir(mode=0o755)
        materialize(root,archive)
        destinations=[]
        for item in changes:
            dest=root.joinpath(*PurePosixPath(item["path"]).parts)
            if not dest.is_file() or dest.is_symlink():
                raise ValueError("Candidate file missing")
            destinations.append((dest,item["replacement"]))
        # Materialize all changes in the same disposable workspace. Never touch the real checkout.
        for dest,source in destinations:
            dest.write_text(source,encoding="utf-8")
        # Expose only tracked source plus the bounded candidate changes. No .git or host credentials.
        for directory in root.rglob("*"):
            if directory.is_dir(): directory.chmod(0o755)
        for iteration in range(1,3):
            checkpoint()
            name="cartpulse-swarm-"+uuid.uuid4().hex
            try:
                result=run_container(root,image_id,name)
            finally:
                # A subprocess timeout must not leave candidate code running.
                try: command(["rm","-f",name],10)
                except (OSError,subprocess.SubprocessError): pass
            reports.append({"run":iteration,"exit_code":result.returncode,
                "stdout_sha256":hashlib.sha256(result.stdout).hexdigest(),
                "stderr_sha256":hashlib.sha256(result.stderr).hexdigest()})
            if result.returncode: break
    checkpoint()
    return {"scope":"isolated_python_regressions","image_id":image_id,"runs":reports,
        "passed":len(reports)==2 and all(r["exit_code"]==0 for r in reports),
        "android_verified":False,"full_ci_verified":False}
