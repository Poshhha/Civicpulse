# V5 Experimental Visual Evidence Report

## Implementation

The V5 Photo AI pipeline includes an experimental visual evidence extraction mechanism using CLIP ViT-B/32. The mechanism identifies possible visible physical conditions associated with supported complaint categories.

A separate evidence safety policy restricts observations to approved labels and applies a provisional matching-score threshold of 0.80.

All retained observations require manual officer verification and are marked as uncertain.

## Safety Restrictions

- Rejected and insufficient images cannot generate experimental observations.
- Conflicting image and text predictions cannot generate experimental observations.
- Electrical failure and odour cannot be confirmed through photographs.
- Experimental observations cannot influence automatic root-cause hypotheses.
- Evidence extraction failure does not prevent complaint classification.
- Legacy visual evidence functionality is preserved.

## Automated Testing

| Test Suite | Passed | Total |
|---|---:|---:|
| V3 rejection policy | 12 | 12 |
| V4 rejection policy | 14 | 14 |
| V5 multimodal integration | 30 | 30 |
| Visual evidence safety | 17 | 17 |
| Total | 73 | 73 |

## Real-Image Smoke Testing

Five integration scenarios were tested using one existing blocked drain demonstration photograph.

All five scenarios passed their functional and safety assertions.

No experimental observations were retained in these scenarios. This confirms the filtering behaviour but does not establish visual recognition accuracy.

## Diagnostic Results

The blocked drain demonstration photograph produced five raw CLIP observations:

| Observation | Matching Score | Retained |
|---|---:|---|
| Stagnant water | 0.90305 | No |
| Vegetation in drain | 0.49715 | No |
| Rubbish in drain | 0.37036 | No |
| Sediment in drain | 0.08243 | No |
| Blocked grate | 0.04502 | No |

Stagnant water was excluded by the safety policy. The remaining observations did not meet the provisional threshold.

## Vocabulary Coverage

- Configured category-observation entries: 45
- Available category-observation entries: 25
- Safety-approved available entries: 18

## Limitations

- The evidence threshold has not been independently validated.
- CLIP matching scores are not calibrated probabilities.
- Visual evidence recognition accuracy has not been established.
- Historical evaluation photographs are unavailable.
- Real-image smoke testing used only one photograph.
- Experimental observations are not currently displayed in the officer frontend.
- Experimental observations must not be treated as confirmed physical evidence.

## Deployment Status

Experimental and review-assisted only.

The legacy classifier remains the default implementation. V5 is available through explicit configuration.

No trained model artifacts were modified during visual evidence integration and smoke testing.

## Future Improvements

- Collect independently annotated visual evidence photographs.
- Expand and validate the observation vocabulary.
- Evaluate observation-level precision, recall and F1-score.
- Validate evidence filtering thresholds.
- Provide an explicitly labelled experimental observation interface for officers.