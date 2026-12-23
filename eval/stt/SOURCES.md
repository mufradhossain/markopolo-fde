# Sources of the recordings used in the transcription comparison

The clips are downloaded by `prepare.py` and cached in `clips/`, which is not committed. `manifest.json` records, for every clip, where it came from and its transcript, so the set can be rebuilt exactly.

None of the recordings are of real customers. All of them are published speech corpora.

| Group | Dataset on Hugging Face | Licence | What it is |
|---|---|---|---|
| `bangladesh_natural` | [`meetkai/bengali-asr-eval`](https://huggingface.co/datasets/meetkai/bengali-asr-eval), config `svq_bn_bd` | CC-BY-4.0, CC0-1.0, MIT | Natural Bangladeshi Bangla, the test set |
| `common_voice` | same, config `cv17_bn` | same | Common Voice 17, read sentences |
| `subakko` | same, config `subakko` | same | Bengali speech corpus |
| `fleurs_india` | same, config `fleurs_bn_in` | same | Google FLEURS, Indian Bengali, read sentences |
| `dialects` | same, config `ben10_dialect` | same | Conversations in ten district dialects |
| `code_switched` | same, config `cs_bn_en` | same | Mixed Bangla and English |
| `call_centre_synthetic` | [`kawshikbuet17/bengali-telecom-customer-care-speech`](https://huggingface.co/datasets/kawshikbuet17/bengali-telecom-customer-care-speech) | CC-BY-4.0 | Customer-care phrases. Every clip is synthetic speech, so this group is reported on its own |

The last group exists only to show how each model copes with call-centre vocabulary. Synthetic speech is easier for every model, so it must not be averaged together with the human recordings.
