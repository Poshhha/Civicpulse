# CivicPulse AI — Photo AI V5

## Implementation Summary

Contributor: Kishann
Branch: feature/kishann-photo-ai-final
Target: fix/backend-intelligence
Baseline: 73955bd

### Completed Improvements

- CLIP-based 512-dimensional image feature extraction.
- Trained image category classifier.
- Binary supported-image scope classifier.
- Unsupported and insufficient image rejection.
- Safe text fallback and multimodal integration.
- Mandatory officer verification.
- Experimental visual evidence filtering.
- Separation of experimental evidence from automatic root-cause analysis.
- English and Malay officer interface support.
- Preservation of existing legacy model behaviour.

## Supported Image Categories

- Blocked drain
- Flooding
- Pothole
- Illegal dumping
- Streetlight issue

Bad odour remains a text-based category.

## Model Activation

Legacy Photo AI remains the default.

To enable experimental V5 in PowerShell:

    $env:PHOTO_AI_VERSION = "v5"

To restore the default:

    Remove-Item Env:PHOTO_AI_VERSION -ErrorAction SilentlyContinue

Restart the backend after changing the environment variable.

## Evaluation Results

Historical V2 held-out category classification:
- Accuracy: 94.87%
- Macro F1: 95.32%
- Test samples: 39

These results are not the final V5 reliability results.

V5 fresh holdout evaluation:
- Total images: 55
- Supported: 11
- Unsupported: 43
- Ambiguous: 1
- False acceptance rate: 11.63%
- False rejection rate: 9.09%
- Correct supported acceptance rate: 63.64%
- Accepted-prediction accuracy: 46.67%

The fresh holdout lacks sufficient category balance.
Blocked drain and illegal dumping were not represented
among supported fresh holdout images.

V5 is experimental and is not suitable for autonomous
complaint classification.

## Integration Validation

- Targeted automated tests: 97 passed.
- Inference and evidence smoke checks: 19 passed.
- Frontend production build: passed.
- Full system regression: 183 passed, 5 failed.
- Unchanged baseline regression: 183 passed, 5 failed.
- New failures in the compared regression suite: zero.
- Browser verification: pending.

## Known Shared-Branch Issue

Five complaint activity tests fail because the test
database does not contain the reporting_mode column.

The existing test fixture does not apply
database/phase3_privacy_reporting.sql.

The same failures were reproduced on the unchanged
shared branch at commit 73955bd.

Database and privacy implementations were not modified
as part of this Photo AI contribution.

The existing demo launcher also omits this migration.

## Safety and Limitations

- All V5 predictions require officer verification.
- Model scores are not calibrated probabilities.
- Unsupported images do not receive category suggestions.
- Experimental visual observations are unverified.
- Experimental observations cannot influence automatic
  root-cause hypotheses.
- Streetlight photographs cannot establish electrical
  failure without additional evidence.
- Missing observations do not establish absence of damage.
- Legacy Photo AI remains enabled by default.

## Repository Scope

Raw datasets, intermediate embeddings, temporary
integration scripts, local demo images, credentials
and historical development artifacts are excluded
from the final runtime contribution.

Historical experiments are retained locally.

## Future Improvements

- Collect a larger balanced independent evaluation set.
- Improve pothole and streetlight classification.
- Validate visual evidence thresholds.
- Evaluate score calibration.
- Complete browser-level acceptance testing.
