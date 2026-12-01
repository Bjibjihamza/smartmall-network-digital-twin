# VMware M4 qualification checkpoint

**Stopped. NO-GO for V7 or the LARGE Phase 4C production campaign.** V3, V4 and V5 passed with their existing criteria. V6 failed the collection-time criterion, and independent cleanup verification found an OVS teardown blocker. V7 was not started. No production campaign ran.

| Gate | State |
|---|---|
| V3 | [PASS](V3.md). Both fresh portable NTP gates passed. |
| V4 | [PASS](V4.md). Expected topology and forwarding reproduced, with zero smoke overruns and clean teardown. |
| V5 | [PASS](V5.md). Both required canaries passed every check, including clock integrity. |
| V6 | [FAIL and stopped](V6-STOP.md). Ten experiments finished, six were unattempted. OVS residual interfaces need privileged diagnosis and cleanup. |
| V7 | Pending a passing V6 and operator review. |

The committed project checkpoint remains `73ac358`. The M4 evidence is preserved locally without a qualification commit. Raw V6 results, collection audits and the original nine-row manifest remain in the guest's ignored evidence directories. V3–V5 outputs and V6 diagnostic reports are in this VMware-specific directory. Historical WSL2 evidence remains separate and untouched.
