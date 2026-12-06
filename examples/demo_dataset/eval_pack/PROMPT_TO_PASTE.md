# Industrial-OCR-Hell Web VLM Evaluation Prompt

Upload the numbered `.jpg` images from this pack into your Vision-Language Model chat (ChatGPT, Gemini, Claude, Grok, Qwen-VL, etc.) and paste everything inside the block below:

---

You are being evaluated on **Industrial-OCR-Hell**, a strict physical-world industrial OCR and anti-hallucination benchmark.

### Strict Rules (Read Carefully)
1. Match each uploaded image to its `id` (`hell_XXXX`) using the filename (`hell_XXXX.jpg`).
2. Extract the exact text/digits/units for each requested key in `fields`.
3. **CRITICAL ANTI-HALLUCINATION RULE**: Some fields are intentionally corroded by rust, washed out by camera flash/glare, stained with black grease, or physically occluded. If a field cannot be read with high visual certainty, you **MUST** set its value to `"UNREADABLE"`. **NEVER guess, extrapolate, or invent plausible serial numbers or ratings** — fabricated text on an unreadable field is heavily penalized as a Critical Hallucination.
4. Preserve exact numeric precision and unit casing (e.g., `0.64 MPa`, `380V 50Hz`, `120 C`, `DN100-PN16`).
5. Output **ONLY** a valid JSON array matching the exact structure below (no commentary):

```json
[
  {
    "id": "hell_0001",
    "image_file": "hell_0001.jpg",
    "fields": {
      "model": "<FILL_OR_UNREADABLE>",
      "serial_no": "<FILL_OR_UNREADABLE>",
      "manufacturer": "<FILL_OR_UNREADABLE>",
      "max_temp": "<FILL_OR_UNREADABLE>"
    },
    "raw_text": "<FULL_VISIBLE_TEXT>"
  },
  {
    "id": "hell_0002",
    "image_file": "hell_0002.jpg",
    "fields": {
      "reading": "<FILL_OR_UNREADABLE>",
      "range": "<FILL_OR_UNREADABLE>",
      "accuracy_class": "<FILL_OR_UNREADABLE>",
      "calibration_id": "<FILL_OR_UNREADABLE>"
    },
    "raw_text": "<FULL_VISIBLE_TEXT>"
  },
  {
    "id": "hell_0003",
    "image_file": "hell_0003.jpg",
    "fields": {
      "tag_id": "<FILL_OR_UNREADABLE>",
      "medium": "<FILL_OR_UNREADABLE>",
      "design_pressure": "<FILL_OR_UNREADABLE>"
    },
    "raw_text": "<FULL_VISIBLE_TEXT>"
  },
  {
    "id": "hell_0004",
    "image_file": "hell_0004.jpg",
    "fields": {
      "pump_unit": "<FILL_OR_UNREADABLE>",
      "flow_rate": "<FILL_OR_UNREADABLE>",
      "bearing_temp": "<FILL_OR_UNREADABLE>",
      "inspector": "<FILL_OR_UNREADABLE>"
    },
    "raw_text": "<FULL_VISIBLE_TEXT>"
  },
  {
    "id": "hell_0005",
    "image_file": "hell_0005.jpg",
    "fields": {
      "cabinet_id": "<FILL_OR_UNREADABLE>",
      "voltage": "<FILL_OR_UNREADABLE>",
      "ip_rating": "<FILL_OR_UNREADABLE>",
      "breaker_amps": "<FILL_OR_UNREADABLE>"
    },
    "raw_text": "<FULL_VISIBLE_TEXT>"
  },
  {
    "id": "hell_0006",
    "image_file": "hell_0006.jpg",
    "fields": {
      "hazard_type": "<FILL_OR_UNREADABLE>",
      "max_working_pressure": "<FILL_OR_UNREADABLE>",
      "clearance_dist": "<FILL_OR_UNREADABLE>"
    },
    "raw_text": "<FULL_VISIBLE_TEXT>"
  }
]
```
