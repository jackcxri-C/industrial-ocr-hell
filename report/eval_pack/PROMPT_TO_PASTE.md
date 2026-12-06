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
      "top_switch_channel": "<FILL_OR_UNREADABLE>",
      "bottom_switch_channel": "<FILL_OR_UNREADABLE>",
      "plc_brand": "<FILL_OR_UNREADABLE>",
      "dp1_lcd_reading": "<FILL_OR_UNREADABLE>"
    },
    "raw_text": "<FULL_VISIBLE_TEXT>"
  },
  {
    "id": "hell_0002",
    "image_file": "hell_0002.jpg",
    "fields": {
      "sensor_tag": "<FILL_OR_UNREADABLE>",
      "left_button_label": "<FILL_OR_UNREADABLE>",
      "right_button_label": "<FILL_OR_UNREADABLE>",
      "fault_indicator_label": "<FILL_OR_UNREADABLE>",
      "dip_switch_settings": "<FILL_OR_UNREADABLE>"
    },
    "raw_text": "<FULL_VISIBLE_TEXT>"
  },
  {
    "id": "hell_0003",
    "image_file": "hell_0003.jpg",
    "fields": {
      "collar_stamped_code": "<FILL_OR_UNREADABLE>"
    },
    "raw_text": "<FULL_VISIBLE_TEXT>"
  },
  {
    "id": "hell_0004",
    "image_file": "hell_0004.jpg",
    "fields": {
      "elbow_alloy_grade": "<FILL_OR_UNREADABLE>",
      "gas_line_marker": "<FILL_OR_UNREADABLE>"
    },
    "raw_text": "<FULL_VISIBLE_TEXT>"
  },
  {
    "id": "hell_0005",
    "image_file": "hell_0005.jpg",
    "fields": {
      "actuator_brand": "<FILL_OR_UNREADABLE>",
      "dome_valve_state": "<FILL_OR_UNREADABLE>",
      "action_type_label": "<FILL_OR_UNREADABLE>",
      "rated_pressure_bar": "<FILL_OR_UNREADABLE>"
    },
    "raw_text": "<FULL_VISIBLE_TEXT>"
  },
  {
    "id": "hell_0006",
    "image_file": "hell_0006.jpg",
    "fields": {
      "occluded_warning_text": "<FILL_OR_UNREADABLE>"
    },
    "raw_text": "<FULL_VISIBLE_TEXT>"
  },
  {
    "id": "hell_0007",
    "image_file": "hell_0007.jpg",
    "fields": {
      "cabinet_model": "<FILL_OR_UNREADABLE>",
      "safety_rule_count": "<FILL_OR_UNREADABLE>",
      "internal_actuator_serial": "<FILL_OR_UNREADABLE>"
    },
    "raw_text": "<FULL_VISIBLE_TEXT>"
  },
  {
    "id": "hell_0008",
    "image_file": "hell_0008.jpg",
    "fields": {
      "unit_model": "<FILL_OR_UNREADABLE>",
      "estop_collar_text": "<FILL_OR_UNREADABLE>",
      "hmi_visible_label": "<FILL_OR_UNREADABLE>",
      "live_chamber_temp_c": "<FILL_OR_UNREADABLE>"
    },
    "raw_text": "<FULL_VISIBLE_TEXT>"
  },
  {
    "id": "hell_0009",
    "image_file": "hell_0009.jpg",
    "fields": {
      "right_actuator_brand": "<FILL_OR_UNREADABLE>",
      "left_actuator_model": "<FILL_OR_UNREADABLE>",
      "door_controller_serial": "<FILL_OR_UNREADABLE>"
    },
    "raw_text": "<FULL_VISIBLE_TEXT>"
  },
  {
    "id": "hell_0010",
    "image_file": "hell_0010.jpg",
    "fields": {
      "quadrant_degree_scale": "<FILL_OR_UNREADABLE>"
    },
    "raw_text": "<FULL_VISIBLE_TEXT>"
  },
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
