# Phase M2.2 historical evidence recovery validation

**Result: PASS. GO for M2.3 toolchain preparation.** The historical inputs required by the migration plan are accessible and verified on VMware. Full V0 still requires Mininet and zero skips. Experimental collection remains on hold until the remaining migration gates pass.

## Transfer and publication

The operator reported 2,885 original files recovered from the WSL2 historical archive and 807 from the original checkout. Each matched the trusted manifests on WSL2. No backup copy was needed. The five compressed bundles arrived over SCP and passed the transport SHA-256 check again on VMware.

On VMware, the checksum lists regenerated from the tracked catalogue, receipt and manifests matched the existing trusted lists byte-for-byte. Each bundle passed its exact path inventory and per-file SHA-256 checks in fresh staging. The destination trees were checked again after the offline regressions, including exact file inventories and SHA-256 for all 3,692 files.

| Evidence | Files verified | Published destination |
|---|---:|---|
| SMALL | 2,519 | `~/projects/smartmall-data-archive/` |
| LARGE Phase 3 | 366 | `~/projects/smartmall-data-archive/` |
| LARGE Phase 4B precheck | 243 | `~/smartmall-wsl2-reference/phase4b/` |
| Excluded Phase 4C attempt 1 | 116 | `~/smartmall-wsl2-forensics/attempt1/` |
| Excluded Phase 4C attempt 2 | 448 | `~/smartmall-wsl2-forensics/attempt2/` |

The reference and forensic directories are outside the active archive lookup. The dataset builder refused each excluded campaign when explicitly supplied, before creating a dataset. Originals, collection-time audits and bundle files were preserved. The 3,692-file scope covers all five tracked inventories. Legacy `docs/history/` is outside that manifest scope and is optional for this checkpoint.

## Offline regression results

| Check | Result |
|---|---|
| SMALL full catalogue | **2,528/2,528** matched, including the nine tracked processed files. The check used the isolated SMALL staging tree and reported zero missing, changed or uncatalogued entries. |
| Offline test suite | **188 passed, 5 skipped** out of 193. All five skips require Mininet. No historical-evidence skip remained. |
| SMALL dataset rebuild | **165 experiments, 1,431 windows, 19 quality checks passed**. CSVs matched byte-for-byte. Parsed JSON content matched after excluding the rebuild timestamp and source hashes in the build manifest. Two other JSON files differed only in line endings. The tracked dataset stayed untouched. |
| Archive-wide scenario re-audit | **191 PASS, 2 expected FAIL** across all 169 SMALL and 24 LARGE Phase 3 scenario folders. The older report counted 168 SMALL folders. Both failures were the documented Phase 3 applicability rejections on L39, at 50% inter-switch loss and inter-switch congestion. |
| LARGE Phase 3 | Applicability **4/6 PASS** and pilot **18/18 PASS**. Archived audit outcomes, observability, connectivity and forwarding results matched. Current reports additionally contain channel and run metadata. |
| LARGE Phase 4B reference | **16/16 audit PASS**, **16/16 design predictions confirmed**. The parsed report matched the tracked baseline apart from the current auditor hash. |
| Phase 4C forensic re-audits | Attempt 1 **1 PASS, 7 FAIL**. Attempt 2 **15 PASS, 15 FAIL**, matching all 30 archived per-run verdicts. Both campaigns remain excluded in full. |

Rebuilds and audits wrote only to temporary validation output outside the repository and archive trees. This phase did not install experimental packages, launch experiments or change acceptance criteria.

## Checkpoint and next gate

M2.1 checkpoint `b082690` supplies the accepted clock evidence. M2.2 closes the historical evidence recovery gate. Proceed with M2.3 toolchain preparation, then run the complete zero-skip V0 and the subsequent environment and VMware equivalence checks before experimental collection.

[Recovery inventory and verification procedure](VMWARE_HISTORICAL_EVIDENCE_RECOVERY.md) · [Linux migration plan](LINUX_EXPERIMENT_ENVIRONMENT_MIGRATION.md)
