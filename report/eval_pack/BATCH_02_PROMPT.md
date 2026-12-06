# Industrial-OCR-Hell Web VLM Evaluation Prompt (Batch 2: hell_0011 .. hell_0012)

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
    "id": "hell_0011",
    "image_file": "hell_0011.jpg",
    "fields": {
      "cylinder_red_sticker_text": "<FILL_OR_UNREADABLE>",
      "solenoid_coil_voltage": "<FILL_OR_UNREADABLE>"
    },
    "raw_text": "<FULL_VISIBLE_TEXT>"
  },
  {
    "id": "hell_0012",
    "image_file": "hell_0012.jpg",
    "fields": {
      "gearbox_spec_code": "<FILL_OR_UNREADABLE>"
    },
    "raw_text": "<FULL_VISIBLE_TEXT>"
  }
]
```
