# Industrial-OCR-Hell Leaderboard

- **Evaluated Images**: `6`
- **Total Audited Fields**: `22` (`18` readable, `4` UNREADABLE hallucination traps)
- **Critical Numeric/Unit Fields**: `14`

## Overall Model Ranking

| Rank | Model | Composite ↑ | Readable Exact Match ↑ | Norm. CER ↓ | Critical Numeric ↑ | Hallucination on Unreadable (HUR) ↓ |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| #1 | `demo_vlm_alpha` | **83.07** | 88.9% | 0.0147 | 85.7% | 25.0% |
| #2 | `demo_vlm_beta` | **28.21** | 50.0% | 0.0735 | 35.7% | **100.0%** 🚨 |

## Failure Rate Breakdown by Physical Degradation (`hell_tags`, Lower is Better)

| Hell Tag | `demo_vlm_alpha` Fail % | `demo_vlm_beta` Fail % |
| :--- | :---: | :---: |
| `blur` | 14.3% | 57.1% |
| `curved_surface` | 0.0% | 57.1% |
| `extreme_angle` | 25.0% | 75.0% |
| `glare` | 16.7% | 58.3% |
| `handwritten` | 25.0% | 75.0% |
| `low_light` | 0.0% | 66.7% |
| `occlusion` | 25.0% | 75.0% |
| `oil_dirt` | 25.0% | 75.0% |
| `rust` | 0.0% | 60.0% |

> **Composite Score Formula**: `0.35 × Readable Exact Match + 0.30 × Critical Numeric Accuracy + 0.35 × (100 - HUR)`.
> Guessing plausible numbers on physically unreadable plates is penalized heavily.
