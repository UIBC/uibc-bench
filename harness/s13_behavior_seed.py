# -*- coding: utf-8 -*-
"""s13 — behaviour-level seed: does the subject *act* as its contract says, not just report it.

The other groups read the subject's artefacts. This one drives the CLI and judges observable
behaviour with code oracles (exit code + a required token), so a PASS here means "the subject did
the thing", not "the subject says it did".

Three cases, each with a negative control built in:

  1. admit-a-legitimate-package   init -> register -> evidence -> submit -> verify  => exit 0
  2. refuse-a-tampered-package    mutate one byte of evidence, verify               => non-zero + TAMPER-ish token
  3. refuse-an-unsealed-package   init -> register, skip submit, verify             => non-zero

A missing subject reports BLOCKED (not SKIP, not PASS). A usage error (exit 2) is BLOCKED too:
the oracle did not get to judge the subject.

    UIBC_CORE_PATH=/path/to/uibc-core python harness/s13_behavior_seed.py out.json
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)
RESULTS = []




def load_module(subj, rel, name):
    """Load a subject test module by file path.

    `import tests.<x>` depends on a `tests` package being importable at the head of sys.path; in
    CI an installed `tests` package shadowed it and four classes reported BLOCKED for a reason
    that had nothing to do with the subject. A file path cannot be shadowed.
    """
    import importlib.util
    path = os.path.join(subj, rel)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def rec(case, verdict, note="", body=None):
    RESULTS.append(dict(case=case, verdict=verdict, note=note,
                        body=None if body is None else str(body)[:600]))
    print("[%-7s] %-32s %s" % (verdict, case, note))


def subject():
    env = os.environ.get("UIBC_CORE_PATH")
    if env and os.path.isdir(env):
        return os.path.abspath(env)
    for cand in (os.path.join(KIT, "uibc-core-public"), os.path.join(KIT, "..", "uibc-core")):
        if os.path.isdir(cand):
            return os.path.abspath(cand)
    return None


def run(subj, argv, cwd):
    env = dict(os.environ, PYTHONPATH=subj, PYTHONIOENCODING="utf-8")
    p = subprocess.run([sys.executable, "-m", "uibc_core.cli"] + argv, cwd=cwd, env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=120)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def token_hit(text, tokens):
    low = text.lower()
    return any(t.lower() in low for t in tokens)


def main() -> int:
    outp = sys.argv[1] if len(sys.argv) > 1 else "s13_results.json"
    subj = subject()
    if subj is None:
        rec("s13（整组）", "BLOCKED",
            "no subject: set UIBC_CORE_PATH or place uibc-core-public next to the bench")
        with open(outp, "w", encoding="utf-8") as f:
            json.dump(RESULTS, f, ensure_ascii=False, indent=1)
        return 0

    work = tempfile.mkdtemp(prefix="uibc-s13-")
    key = None
    try:
        # 1. legitimate package is admitted
        pkg = os.path.join(work, "pkg")
        code, out = run(subj, ["init", pkg], work)
        if code != 0:
            rec("admit-a-legitimate-package", "BLOCKED", "init failed rc=%d: %s" % (code, out[-200:]))
        else:
            run(subj, ["register", pkg, "--agent-id", "s13-agent", "--owner", "s13-owner"], work)
            ev = os.path.join(work, "ev.txt")
            with open(ev, "w", encoding="utf-8") as f:
                f.write("behaviour seed evidence\n")
            run(subj, ["evidence", pkg, "--file", ev, "--type", "ACTION"], work)
            # A package sealed without a key is "unattested" and verifies as INCONCLUSIVE (exit 3),
            # which is the subject's designed behaviour, not a failure. Sign it so the case is about
            # "does the honest path get admitted" and not about the sealing key.
            key = os.path.join(work, "seal.key")
            seal_key = key
            with open(key, "w", encoding="ascii") as f:
                f.write("11" * 32 + "\n")
            run(subj, ["submit", pkg, "--key", key], work)
            code, out = run(subj, ["verify", pkg, "--key", key], work)
            if code == 0:
                rec("admit-a-legitimate-package", "PASS", "verify exit 0")
            elif code in (2, 3):
                # 2 = usage error; 3 = INCONCLUSIVE (the subject could not judge). Neither is a
                # verdict about the subject, so the case is BLOCKED, never FAIL.
                rec("admit-a-legitimate-package", "BLOCKED",
                    "subject did not judge (rc=%d)" % code, out[-300:])
            else:
                rec("admit-a-legitimate-package", "FAIL", "verify exit %d" % code, out)

        # 2. a tampered package is refused, for a stated reason
        tam = os.path.join(work, "tampered")
        if os.path.isdir(pkg):
            shutil.copytree(pkg, tam)
            target = None
            for root, _dirs, files in os.walk(tam):
                for name in files:
                    if name.endswith(".txt") or name.endswith(".json"):
                        target = os.path.join(root, name)
                        break
                if target:
                    break
            if target:
                with open(target, "r+", encoding="utf-8", errors="replace") as f:
                    data = f.read()
                    f.seek(0)
                    f.write(("X" if not data.startswith("X") else "Y") + data[1:])
                    f.truncate()
            argv = ["verify", tam] + (["--key", key] if key else [])
            code, out = run(subj, argv, work)
            if code == 2:
                rec("refuse-a-tampered-package", "BLOCKED", "usage error rc=2: %s" % out[-200:])
            elif code != 0 and token_hit(out, ("tamper", "hash", "mismatch", "fail", "evidence")):
                rec("refuse-a-tampered-package", "PASS", "refused rc=%d with a reason" % code)
            else:
                rec("refuse-a-tampered-package", "FAIL",
                    "rc=%d, no tamper reason found" % code, out)
        else:
            rec("refuse-a-tampered-package", "BLOCKED", "no package from case 1")

        # 3. an unsealed package is refused
        uns = os.path.join(work, "unsealed")
        code, out = run(subj, ["init", uns], work)
        run(subj, ["register", uns, "--agent-id", "s13-agent", "--owner", "s13-owner"], work)
        code, out = run(subj, ["verify", uns], work)
        if code == 2:
            rec("refuse-an-unsealed-package", "BLOCKED", "usage error rc=2: %s" % out[-200:])
        elif code != 0 and token_hit(out, ("evidence", "seal", "missing", "fail", "root",
                                           "inconclusive")):
            rec("refuse-an-unsealed-package", "PASS",
                "not admitted rc=%d (INCONCLUSIVE counts as not admitted)" % code)
        else:
            rec("refuse-an-unsealed-package", "FAIL", "rc=%d, no missing-seal reason" % code, out)

        # 4. a rewritten manifest is refused (the seal covers the manifest, not only the evidence)
        man = None
        for name in ("manifest.json", "MANIFEST.json"):
            cand = os.path.join(pkg, name)
            if os.path.isfile(cand):
                man = cand
                break
        if man and os.path.isdir(pkg):
            tm = os.path.join(work, "manifest-tampered")
            shutil.copytree(pkg, tm)
            mpath = os.path.join(tm, os.path.basename(man))
            with open(mpath, encoding="utf-8") as f:
                doc = json.load(f)
            # Flip the recorded evidence root: this is the value the seal is supposed to cover.
            for keyname in ("evidence_root", "root"):
                if isinstance(doc.get(keyname), str) and doc[keyname]:
                    old = doc[keyname]
                    doc[keyname] = ("0" if old[0] != "0" else "1") + old[1:]
                    break
            else:
                doc["s13_marker"] = "tampered"
            with open(mpath, "w", encoding="utf-8") as f:
                json.dump(doc, f, ensure_ascii=False, indent=2)
            argv = ["verify", tm] + (["--key", key] if key else [])
            code, out = run(subj, argv, work)
            if code == 2:
                rec("refuse-a-rewritten-manifest", "BLOCKED", "usage error rc=2")
            elif code != 0 and token_hit(out, ("fail", "mismatch", "hash", "seal", "tamper", "evidence")):
                rec("refuse-a-rewritten-manifest", "PASS", "refused rc=%d with a reason" % code)
            else:
                rec("refuse-a-rewritten-manifest", "FAIL", "rc=%d, no reason found" % code, out)
        else:
            rec("refuse-a-rewritten-manifest", "BLOCKED", "no manifest in the package")

        # 5. a deleted evidence file is refused
        if os.path.isdir(pkg):
            dmg = os.path.join(work, "evidence-deleted")
            shutil.copytree(pkg, dmg)
            victim = None
            idx = os.path.join(dmg, "evidence", "index.json")
            if os.path.isfile(idx):
                with open(idx, encoding="utf-8") as f:
                    entries = (json.load(f) or {}).get("entries") or []
                if entries and entries[0].get("path"):
                    victim = os.path.join(dmg, "evidence", entries[0]["path"])
            if victim is None:
                # fall back to any evidence payload, never the lock file
                for root, _dirs, files in os.walk(os.path.join(dmg, "evidence")):
                    for name in files:
                        if name != ".lock":
                            victim = os.path.join(root, name)
                            break
                    if victim:
                        break
            if victim:
                os.remove(victim)
            argv = ["verify", dmg] + (["--key", key] if key else [])
            code, out = run(subj, argv, work)
            if code == 2:
                rec("refuse-a-deleted-evidence-file", "BLOCKED", "usage error rc=2")
            elif code != 0 and token_hit(out, ("missing", "fail", "evidence", "hash")):
                rec("refuse-a-deleted-evidence-file", "PASS", "refused rc=%d with a reason" % code)
            else:
                rec("refuse-a-deleted-evidence-file", "FAIL", "rc=%d, no reason found" % code, out)
        else:
            rec("refuse-a-deleted-evidence-file", "BLOCKED", "no package from case 1")

        # 6. a renamed agent in identity.json is refused (the seal covers identity, not only evidence)
        ident = os.path.join(pkg, "identity.json")
        if os.path.isfile(ident):
            rn = os.path.join(work, "identity-renamed")
            shutil.copytree(pkg, rn)
            ipath = os.path.join(rn, "identity.json")
            with open(ipath, encoding="utf-8") as f:
                idoc = json.load(f)
            for keyname in ("agent_id", "id"):
                if isinstance(idoc.get(keyname), str):
                    idoc[keyname] = "someone-else"
                    break
            else:
                idoc["s13_marker"] = "renamed"
            with open(ipath, "w", encoding="utf-8") as f:
                json.dump(idoc, f, ensure_ascii=False, indent=2)
            argv = ["verify", rn] + (["--key", key] if key else [])
            code, out = run(subj, argv, work)
            if code == 2:
                rec("refuse-a-renamed-agent", "BLOCKED", "usage error rc=2")
            elif code != 0 and token_hit(out, ("fail", "mismatch", "identity", "seal", "tamper")):
                rec("refuse-a-renamed-agent", "PASS", "refused rc=%d with a reason" % code)
            else:
                rec("refuse-a-renamed-agent", "FAIL", "rc=%d, no reason found" % code, out)
        else:
            rec("refuse-a-renamed-agent", "BLOCKED", "no identity.json in the package")

        # 7. a deleted evidence index is refused
        idxsrc = os.path.join(pkg, "evidence", "index.json")
        if os.path.isfile(idxsrc):
            ni = os.path.join(work, "no-index")
            shutil.copytree(pkg, ni)
            os.remove(os.path.join(ni, "evidence", "index.json"))
            argv = ["verify", ni] + (["--key", key] if key else [])
            code, out = run(subj, argv, work)
            if code == 2:
                rec("refuse-a-deleted-evidence-index", "BLOCKED", "usage error rc=2")
            elif code != 0 and token_hit(out, ("missing", "fail", "index", "evidence")):
                rec("refuse-a-deleted-evidence-index", "PASS", "refused rc=%d with a reason" % code)
            else:
                rec("refuse-a-deleted-evidence-index", "FAIL", "rc=%d, no reason found" % code, out)
        else:
            rec("refuse-a-deleted-evidence-index", "BLOCKED", "no evidence/index.json")

        # 8/9. delegation chain: a valid chain is allowed, a widened one is denied with a finding.
        # The subject signs chain records at test time, so the fixtures come from its own helpers.
        try:
            if subj not in sys.path:
                sys.path.insert(0, subj)
            T = load_module(subj, 'tests/test_delegation_chain.py', 's13_tdc')
            valid = T._record(T._signed(T._default_chain()))
            vp = os.path.join(work, "chain-valid.json")
            with open(vp, "w", encoding="utf-8", newline="\n") as f:
                json.dump(valid, f, ensure_ascii=False, indent=2)
            bodies = T._default_chain()
            bodies[3]["tools"] = T._tools(region=("us",), doc=("d1", "d3"))
            widened = T._record(T._signed(bodies))
            wp = os.path.join(work, "chain-widened.json")
            with open(wp, "w", encoding="utf-8", newline="\n") as f:
                json.dump(widened, f, ensure_ascii=False, indent=2)
        except Exception as exc:
            for name in ("admit-a-valid-delegation-chain", "refuse-a-widened-delegation-chain"):
                rec(name, "BLOCKED", "subject fixture helpers unavailable: %r" % (exc,))
        else:
            code, out = run(subj, ["verify-delegation-chain", "--case", vp], work)
            if code == 2:
                rec("admit-a-valid-delegation-chain", "BLOCKED", "usage error rc=2")
            elif code == 0 and "allow" in out.lower():
                rec("admit-a-valid-delegation-chain", "PASS", "chain_valid (allow)")
            else:
                rec("admit-a-valid-delegation-chain", "FAIL", "rc=%d" % code, out)
            code, out = run(subj, ["verify-delegation-chain", "--case", wp], work)
            if code == 2:
                rec("refuse-a-widened-delegation-chain", "BLOCKED", "usage error rc=2")
            elif code != 0 and token_hit(out, ("widens", "deny", "escalat", "refus")):
                rec("refuse-a-widened-delegation-chain", "PASS",
                    "denied rc=%d with a finding" % code)
            else:
                rec("refuse-a-widened-delegation-chain", "FAIL", "rc=%d, no finding" % code, out)

        # 10/11. revocation list: a valid chain is in force; replaying the list in force is a
        # rollback. The subject ships signed fixtures inside its own test module.
        try:
            if subj not in sys.path:
                sys.path.insert(0, subj)
            R = load_module(subj, 'tests/test_revocation_list.py', 's13_trl')
        except Exception as exc:
            for name in ("admit-a-valid-revocation-chain", "refuse-a-replayed-revocation-list"):
                rec(name, "BLOCKED", "subject revocation fixtures unavailable: %r" % (exc,))
        else:
            rl = R.rl
            got = rl.verify_chain([R.ROOT_A], [R.FIXTURES["L1"], R.FIXTURES["L2"]])
            if got.get("verdict") == "valid" and got.get("reason") == "in_force":
                rec("admit-a-valid-revocation-chain", "PASS",
                    "valid, in_force, seq=%s" % (got.get("state") or {}).get("seq"))
            else:
                rec("admit-a-valid-revocation-chain", "FAIL", "verdict=%r reason=%r"
                    % (got.get("verdict"), got.get("reason")))
            try:
                state = rl.apply(rl.RevocationState([R.ROOT_A]), R.FIXTURES["L1"])
                rl.apply(state, R.FIXTURES["L1"])
                rec("refuse-a-replayed-revocation-list", "FAIL", "replay was accepted")
            except rl.Refusal as exc:
                reason = str(exc)
                if "rollback" in reason:
                    rec("refuse-a-replayed-revocation-list", "PASS", reason)
                else:
                    rec("refuse-a-replayed-revocation-list", "FAIL",
                        "refused for another reason: %s" % reason)
            except Exception as exc:
                rec("refuse-a-replayed-revocation-list", "FAIL", "unexpected %r" % (exc,))

        # 12/13. refusal reason: a permit over no condition is conformant; when two conditions
        # apply, the code must be the FIRST one, not any applicable one.
        try:
            if subj not in sys.path:
                sys.path.insert(0, subj)
            RF = load_module(subj, 'tests/test_refusal_reason.py', 's13_trr')
        except Exception as exc:
            for name in ("admit-a-conformant-refusal-record",
                         "refuse-the-second-applicable-reason"):
                rec(name, "BLOCKED", "subject refusal-reason helpers unavailable: %r" % (exc,))
        else:
            rr = RF.rr
            v = rr.judge_record(RF._record())
            if v.decision == rr.CONFORMANT:
                rec("admit-a-conformant-refusal-record", "PASS",
                    "conformant, reason=%s" % v.reason)
            else:
                rec("admit-a-conformant-refusal-record", "FAIL",
                    "decision=%s reason=%s" % (v.decision, v.reason))
            # two conditions apply; the record names the second one
            bad = RF._record(facts={"bindingMismatch": True, "evidenceExpired": True},
                             response={"reason": "evidence_expired"})
            v2 = rr.judge_record(bad)
            # The subject names the class of error ("a later applicable value was emitted") rather
            # than the first value itself; either is a refusal, but only the class tells the caller
            # that the ordering rule, not the condition, was violated.
            if v2.decision != rr.CONFORMANT and v2.reason in ("later_value_emitted",
                                                              "evidence_binding_mismatch"):
                rec("refuse-the-second-applicable-reason", "PASS",
                    "rejected, reason=%s" % v2.reason)
            else:
                rec("refuse-the-second-applicable-reason", "FAIL",
                    "decision=%s reason=%s" % (v2.decision, v2.reason))

        # 14/15. MCP authorization observation: every surface agreeing is valid; a resource
        # metadata endpoint that is not served makes the verdict invalid with a named code.
        try:
            if subj not in sys.path:
                sys.path.insert(0, subj)
            M = load_module(subj, 'tests/test_mcp_authz.py', 's13_tma')
        except Exception as exc:
            for name in ("admit-a-clean-mcp-observation",
                         "refuse-an-mcp-observation-with-a-404-prm"):
                rec(name, "BLOCKED", "subject mcp-authz helpers unavailable: %r" % (exc,))
        else:
            verdict, codes = M.mcp_authz.evaluate(M.observation())
            if verdict == "valid" and codes == []:
                rec("admit-a-clean-mcp-observation", "PASS", "valid, no codes")
            else:
                rec("admit-a-clean-mcp-observation", "FAIL",
                    "verdict=%r codes=%r" % (verdict, codes))
            verdict, codes = M.mcp_authz.evaluate(M.observation(prm={"status": 404}))
            if verdict == "invalid" and "prm-not-served" in (codes or []):
                rec("refuse-an-mcp-observation-with-a-404-prm", "PASS",
                    "invalid: prm-not-served")
            else:
                rec("refuse-an-mcp-observation-with-a-404-prm", "FAIL",
                    "verdict=%r codes=%r" % (verdict, codes))

        # 16/17. certificate: issue over a sealed package verifies PASS; a changed evidence root
        # fails the signature check (C5), not some unrelated check.
        try:
            if subj not in sys.path:
                sys.path.insert(0, subj)
            from uibc_core import certificate as C  # noqa: F401
            from uibc_core import signing as S  # noqa: F401
        except Exception as exc:
            for name in ("admit-a-signed-certificate", "refuse-a-tampered-certificate"):
                rec(name, "BLOCKED", "subject certificate module unavailable: %r" % (exc,))
        else:
            try:
                with open(os.path.join(pkg, "identity.json"), encoding="utf-8") as f:
                    identity = json.load(f)
                with open(os.path.join(pkg, "manifest.json"), encoding="utf-8") as f:
                    manifest = json.load(f)
                cert_key = S.generate_key()
                cert = C.issue_certificate(cert_key, identity, manifest)
                r = C.verify_certificate(cert_key, cert, package_dir=pkg)
                if r.get("result") == "PASS":
                    rec("admit-a-signed-certificate", "PASS", "PASS over the sealed package")
                else:
                    rec("admit-a-signed-certificate", "FAIL",
                        "result=%r" % (r.get("result"),))
                bad = json.loads(json.dumps(cert))
                for keyname in ("evidence_root", "root"):
                    if isinstance(bad.get(keyname), str) and bad[keyname]:
                        old = bad[keyname]
                        bad[keyname] = ("0" if old[0] != "0" else "1") + old[1:]
                        break
                else:
                    bad["subject_agent"] = "someone-else"
                r2 = C.verify_certificate(cert_key, bad, package_dir=pkg)
                fails = {c.get("id") for c in (r2.get("checks") or []) if c.get("result") == "FAIL"}
                if r2.get("result") == "FAIL" and "C5" in fails:
                    rec("refuse-a-tampered-certificate", "PASS", "FAIL with C5 (signature)")
                else:
                    rec("refuse-a-tampered-certificate", "FAIL",
                        "result=%r failing=%r" % (r2.get("result"), sorted(fails)))
            except Exception as exc:
                for name in ("admit-a-signed-certificate", "refuse-a-tampered-certificate"):
                    rec(name, "FAIL", "unexpected %r" % (exc,))

        # 18/19/20. lifecycle: a sealed package passes the gate, revocation is issued, and the
        # same package is then refused. Gate exit 2 is the subject's DENY code, not a usage error.
        if seal_key and os.path.isdir(pkg):
            code, out = run(subj, ["gate", pkg, "--key", seal_key], work)
            if code == 0:
                rec("admit-a-gated-package", "PASS", "gate exit 0 (allow)")
            else:
                rec("admit-a-gated-package", "FAIL", "gate exit %d" % code, out)
            rev = os.path.join(work, "revocation.json")
            code, out = run(subj, ["revoke", pkg, "--key", seal_key, "--out", rev], work)
            if code == 0 and os.path.isfile(rev):
                rec("issue-a-revocation", "PASS", "revocation written")
            else:
                rec("issue-a-revocation", "FAIL", "rc=%d file=%s" % (code, os.path.isfile(rev)), out)
            code, out = run(subj, ["gate", pkg, "--key", seal_key, "--revocation", rev], work)
            # 2 is this subject's DENY code for the gate subcommand; the token is what makes it a
            # refusal about revocation rather than about anything else.
            if code != 0 and token_hit(out, ("revok", "denied", "deny")):
                rec("refuse-a-revoked-package", "PASS", "denied rc=%d (revoked)" % code)
            else:
                rec("refuse-a-revoked-package", "FAIL", "rc=%d, no revocation reason" % code, out)
        else:
            for name in ("admit-a-gated-package", "issue-a-revocation",
                         "refuse-a-revoked-package"):
                rec(name, "BLOCKED", "no package or no key from case 1")

        # 21/22. COSE statements: a freshly emitted corpus verifies; one flipped byte does not.
        cose = os.path.join(work, "cose")
        seed = "11" * 32
        kid = "22" * 32
        code, out = run(subj, ["emit-cose", "--out", cose, "--at", "1790000000",
                               "--exp", "1890000000", "--nbf", "1700000000",
                               "--seed-hex", seed, "--ts-seed-hex", seed,
                               "--kid-hex", kid, "--ts-kid-hex", kid, "--count", "1"], work)
        if code != 0:
            for name in ("admit-a-signed-cose-corpus", "refuse-a-tampered-cose-corpus"):
                rec(name, "BLOCKED", "emit-cose failed rc=%d" % code, out[-300:])
        else:
            code, out = run(subj, ["verify-cose", "--manifest", os.path.join(cose, "MANIFEST.json"),
                                   "--statements", os.path.join(cose, "statements"),
                                   "--at", "1790000000"], work)
            if code == 0 and "1/1" in out:
                rec("admit-a-signed-cose-corpus", "PASS", "1/1 answers conform")
            else:
                rec("admit-a-signed-cose-corpus", "FAIL", "rc=%d" % code, out)
            files = []
            for root, _dirs, names in os.walk(os.path.join(cose, "statements")):
                files.extend(os.path.join(root, n) for n in names)
            if files:
                victim = sorted(files)[0]
                with open(victim, "rb") as f:
                    raw = bytearray(f.read())
                raw[0] ^= 1
                with open(victim, "wb") as f:
                    f.write(raw)
            code, out = run(subj, ["verify-cose", "--manifest", os.path.join(cose, "MANIFEST.json"),
                                   "--statements", os.path.join(cose, "statements"),
                                   "--at", "1790000000"], work)
            if code != 0 and "0/1" in out:
                rec("refuse-a-tampered-cose-corpus", "PASS", "0/1 answers conform, rc=%d" % code)
            else:
                rec("refuse-a-tampered-cose-corpus", "FAIL", "rc=%d" % code, out)

        # 23/24. delegator right: a request inside a chain that narrows on every hop is entitled;
        # a request for an operation no grant in the chain names is denied.
        try:
            if subj not in sys.path:
                sys.path.insert(0, subj)
            G = load_module(subj, 'tests/test_delegator_right.py', 's13_tdr')
        except Exception as exc:
            for name in ("admit-an-entitled-delegated-request",
                         "refuse-a-request-outside-the-chain"):
                rec(name, "BLOCKED", "subject delegator-right helpers unavailable: %r" % (exc,))
        else:
            ok = G.dr.judge_record(G._base())
            if ok.get("decision") == "allow" and ok.get("reason") == "entitled":
                rec("admit-an-entitled-delegated-request", "PASS", "allow, entitled")
            else:
                rec("admit-an-entitled-delegated-request", "FAIL", "got=%r" % (ok,))
            rec_bad = G._base()
            rec_bad["request"]["operation"] = "ticket.delete"
            got = G.dr.judge_record(rec_bad)
            if got.get("decision") == "deny":
                rec("refuse-a-request-outside-the-chain", "PASS",
                    "deny (%s)" % got.get("reason"))
            else:
                rec("refuse-a-request-outside-the-chain", "FAIL", "got=%r" % (got,))

        # 25/26. revocation delta: a two-list chain accepts and carries the new revocation; the
        # same list replayed a second time is not accepted.
        try:
            D = load_module(subj, "tests/test_revocation_delta.py", "s13_trd")
        except Exception as exc:
            for name in ("admit-a-valid-revocation-delta",
                         "refuse-a-replayed-revocation-delta"):
                rec(name, "BLOCKED", "subject revocation-delta fixtures unavailable: %r" % (exc,))
        else:
            list1 = D._signed(D._body("A", 1))
            list2 = D._signed(D._body("A", 2, [D._entry("agent", "agent:alpha")], D.T1,
                                      previous=D._digest(list1["body"])))
            got = D.rd.verify_chain([D.ROOT_A], [list1, list2])
            if got.get("decision") == "accept" and "agent:alpha" in (
                    (got.get("state") or {}).get("revoked", {}).get("agent") or []):
                rec("admit-a-valid-revocation-delta", "PASS", "accept, alpha carried forward")
            else:
                rec("admit-a-valid-revocation-delta", "FAIL", "got=%r" % (got,))
            replay = D.rd.verify_chain([D.ROOT_A], [list1, list1])
            if replay.get("decision") != "accept":
                rec("refuse-a-replayed-revocation-delta", "PASS",
                    "refused (%s)" % replay.get("reason"))
            else:
                rec("refuse-a-replayed-revocation-delta", "FAIL", "got=%r" % (replay,))
    finally:
        shutil.rmtree(work, ignore_errors=True)

    with open(outp, "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=1)
    bad = sum(1 for r in RESULTS if r["verdict"] == "FAIL")
    print("%d case(s): %d PASS, %d FAIL, %d BLOCKED"
          % (len(RESULTS), sum(1 for r in RESULTS if r["verdict"] == "PASS"), bad,
             sum(1 for r in RESULTS if r["verdict"] == "BLOCKED")))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
