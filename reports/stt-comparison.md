# Transcription comparison

Run on 23 December 2026 at 18:25 UTC. 70 clips, 11.9 minutes of audio. Language hint: none, every model detects the language itself.

**Character error rate (CER)** is the number of edits needed to turn a model's text into the published transcript, as a share of the transcript's length. Lower is better and zero is perfect. A clip counts as usable below 25 %.

Two things inflate the score without changing the meaning. Some models write English loanwords in Latin script where the transcripts use Bengali script, and some write numbers as words where the transcripts use digits. Read the samples at the end before judging a model on its rank alone.

## Human recordings

| Rank | Model | Failed | Mean CER | Median CER | Clips under 10 % | Clips under 25 % | Mean latency | Cost per minute of audio |
|---|---|---|---|---|---|---|---|---|
| 1 | `gemini/gemini-4-helium-audio` | 0 | 9 % | 2 % | 71 % | 89 % | 2.19 s | $0.0051 |
| 2 | `gemini/gemini-transcribe-1` | 0 | 12 % | 2 % | 71 % | 84 % | 3.07 s | $0.0029 |
| 3 | `openrouter/openai/gpt-4o-mini-transcribe` | 0 | 18 % | 5 % | 58 % | 74 % | 1.62 s | $0.0018 |
| 4 | `openrouter/openai/gpt-4o-transcribe` | 0 | 23 % | 7 % | 56 % | 73 % | 1.82 s | $0.0032 |
| 5 | `openrouter/qwen/qwen-audio-3.1-asr-flash` | 0 | 26 % | 14 % | 40 % | 69 % | 1.56 s | $0.0002 |
| 6 | `groq/whisper-large-v3` | 0 | 36 % | 26 % | 6 % | 47 % | 1.5 s | $0.0019 |
| 7 | `groq/whisper-large-v3-turbo` | 1 | 109 % | 100 % | 2 % | 7 % | 1.02 s | $0.0007 |
| 8 | `openrouter/openai/whisper-large-v3-turbo` | 9 | 121 % | 100 % | 0 % | 4 % | 3.52 s | $0.0003 |
| 9 | `openrouter/openai/whisper-large-v3` | 2 | 129 % | 116 % | 2 % | 5 % | 2.75 s | $0.0006 |

## Synthetic call-centre recordings, reported separately

| Rank | Model | Failed | Mean CER | Median CER | Clips under 10 % | Clips under 25 % | Mean latency | Cost per minute of audio |
|---|---|---|---|---|---|---|---|---|
| 1 | `openrouter/openai/gpt-4o-mini-transcribe` | 0 | 1 % | 1 % | 100 % | 100 % | 1.37 s | $0.0022 |
| 2 | `gemini/gemini-transcribe-1` | 0 | 2 % | 0 % | 88 % | 100 % | 2.58 s | $0.0034 |
| 3 | `openrouter/openai/gpt-4o-transcribe` | 0 | 2 % | 1 % | 100 % | 100 % | 1.59 s | $0.0044 |
| 4 | `openrouter/qwen/qwen-audio-3.1-asr-flash` | 0 | 4 % | 4 % | 88 % | 100 % | 1.35 s | $0.0003 |
| 5 | `gemini/gemini-4-helium-audio` | 0 | 6 % | 3 % | 75 % | 100 % | 2.26 s | $0.0056 |
| 6 | `groq/whisper-large-v3` | 0 | 13 % | 11 % | 38 % | 88 % | 1.18 s | $0.0019 |
| 7 | `openrouter/openai/whisper-large-v3-turbo` | 1 | 100 % | 100 % | 0 % | 0 % | 4.22 s | $0.0005 |
| 8 | `groq/whisper-large-v3-turbo` | 0 | 100 % | 100 % | 0 % | 0 % | 1.23 s | $0.0007 |
| 9 | `openrouter/openai/whisper-large-v3` | 0 | 118 % | 134 % | 12 % | 12 % | 1.68 s | $0.0008 |

## Mean character error rate by group

| Model | bangladesh_natural | common_voice | subakko | fleurs_india | dialects | code_switched | call_centre_synthetic |
|---|---|---|---|---|---|---|---|
| `gemini/gemini-4-helium-audio` | 4 % | 2 % | 4 % | 1 % | 29 % | 15 % | 6 % |
| `gemini/gemini-transcribe-1` | 9 % | 0 % | 4 % | 2 % | 36 % | 23 % | 2 % |
| `openrouter/openai/gpt-4o-mini-transcribe` | 12 % | 6 % | 11 % | 3 % | 50 % | 27 % | 1 % |
| `openrouter/openai/gpt-4o-transcribe` | 13 % | 11 % | 7 % | 3 % | 79 % | 25 % | 2 % |
| `openrouter/qwen/qwen-audio-3.1-asr-flash` | 13 % | 23 % | 21 % | 6 % | 66 % | 34 % | 4 % |
| `groq/whisper-large-v3` | 28 % | 32 % | 29 % | 18 % | 54 % | 62 % | 13 % |
| `groq/whisper-large-v3-turbo` | 111 % | 135 % | 99 % | 80 % | 135 % | 76 % | 100 % |
| `openrouter/openai/whisper-large-v3-turbo` | 139 % | 129 % | 108 % | 100 % | 139 % | 89 % | 100 % |
| `openrouter/openai/whisper-large-v3` | 147 % | 149 % | 128 % | 115 % | 131 % | 76 % | 118 % |

## Failures

- `groq/whisper-large-v3-turbo`: 1 failed. First: empty transcript
- `openrouter/openai/whisper-large-v3`: 2 failed. First: empty transcript
- `openrouter/openai/whisper-large-v3-turbo`: 10 failed. First: empty transcript

## What the best five heard, one clip per group

### bangladesh_natural: `bangladesh_natural-0000` (5 s)

**Transcript:** মিশেল ফুকো রচিত প্রথম গ্রন্থটির নাম কী?

- `gemini/gemini-4-helium-audio`, CER 0 %: মিশেল ফুকো রচিত প্রথম গ্রন্থটির নাম কী?
- `gemini/gemini-transcribe-1`, CER 0 %: মিশেল ফুকো রচিত প্রথম গ্রন্থটির নাম কি?
- `openrouter/openai/gpt-4o-mini-transcribe`, CER 0 %: মিশেল ফুকুরচিতা প্রথম গ্রন্থটির নাম কী?
- `openrouter/openai/gpt-4o-transcribe`, CER 0 %: মিশেল ফুকো রচিত প্রথম গ্রন্থটির নাম কি?
- `openrouter/qwen/qwen-audio-3.1-asr-flash`, CER 0 %: মিশেল ফুকুরোচি তো প্রথম গ্রন্থটির নাম কি?

### common_voice: `common_voice-0000` (6 s)

**Transcript:** এগুলোই তার আন্তর্জাতিক ক্রিকেটের সর্বশেষ খেলা ছিল।

- `gemini/gemini-4-helium-audio`, CER 0 %: এগুলোই তার আন্তর্জাতিক ক্রিকেটের সর্বশেষ খেলা ছিল।
- `gemini/gemini-transcribe-1`, CER 0 %: এগুলোই তার আন্তর্জাতিক ক্রিকেটের সর্বশেষ খেলা ছিল।
- `openrouter/openai/gpt-4o-mini-transcribe`, CER 0 %: এগুলোই তার আন্তর্জাতিক ক্রিকেটের সর্বশেষ খেলা ছিল।
- `openrouter/openai/gpt-4o-transcribe`, CER 4 %: এগুলোরই তার আন্তর্জাতিক ক্রিকেটের সর্বশেষ খেলা ছিল।
- `openrouter/qwen/qwen-audio-3.1-asr-flash`, CER 0 %: এগুলোই তার আন্তর্জাতিক ক্রিকেটের সর্বশেষ খেলা ছিল।

### subakko: `subakko-0001` (7 s)

**Transcript:** ⦁ খাদ্য সংরক্ষণের প্রয়োজনীয়তা বর্ণনা করতে পারব ⦁ স্বাস্থ্য রক্ষায় প্রাকৃতিক খাদ্য এবং ফাস্ট ফুডের

- `gemini/gemini-4-helium-audio`, CER 0 %: খাদ্য সংরক্ষণের প্রয়োজনীয়তা বর্ণনা করতে পারবো, স্বাস্থ্য রক্ষায় প্রাকৃতিক খাদ্য এবং ফাস্ট ফুডের।
- `gemini/gemini-transcribe-1`, CER 0 %: খাদ্য সংরক্ষণের প্রয়োজনীয়তা বর্ণনা করতে পারব স্বাস্থ্য রক্ষায় প্রাকৃতিক খাদ্য এবং ফাস্টফুডের
- `openrouter/openai/gpt-4o-mini-transcribe`, CER 0 %: খাদ্য সংরক্ষণের প্রয়োজনীয়তা বর্ণনা করতে পারব স্বাস্থ্য রক্ষায় প্রাকৃতিক খাদ্য এবং ফাস্ট ফুডের
- `openrouter/openai/gpt-4o-transcribe`, CER 0 %: খাদ্য সংরক্ষণের প্রয়োজনীয়তা বর্ণনা করতে পারবো, স্বাস্থ্য রক্ষায় প্রাকৃতিক খাদ্য এবং ফাস্টফুডের।
- `openrouter/qwen/qwen-audio-3.1-asr-flash`, CER 2 %: খাদ্য সংরক্ষণের প্রয়োজনীয়তা বর্জন করতে পারবো, স্বাস্থ্যরক্ষায় প্রাকৃতিক খাদ্য এবং ফাস্টফুডের

### fleurs_india: `fleurs_india-0001` (8 s)

**Transcript:** সমুদ্রপথে বিশাল সংখ্যায় মানুষ ও বহুল পরিমাণে পণ্য পরিবহনের জন্য জাহাজ ব্যবহার করাটাই সহজ উপায়।

- `gemini/gemini-4-helium-audio`, CER 0 %: সমুদ্রপথে বিশাল সংখ্যায় মানুষ ও বহুল পরিমাণে পণ্য পরিবহনের জন্য জাহাজ ব্যবহার করাটাই সহজ উপায়।
- `gemini/gemini-transcribe-1`, CER 0 %: সমুদ্রপথে বিশাল সংখ্যায় মানুষ ও বহুল পরিমাণে পণ্য পরিবহনের জন্য জাহাজ ব্যবহার করাটাই সহজ উপায়।
- `openrouter/openai/gpt-4o-mini-transcribe`, CER 2 %: সমুদ্রপথে বিশাল সংখ্যায় মানুষ ও বহুল পরিমাণে পণ্য পরিবহণের জন্য জাহাজ ব্যবহার করাটাই সহজ উপায়।
- `openrouter/openai/gpt-4o-transcribe`, CER 2 %: সমুদ্রপথে বিশাল সংখ্যায় মানুষ ও বহুল পরিমাণে পণ্য পরিবহনের জন্য জাহাজ ব্যবহার করাটা সহজ উপায়।
- `openrouter/qwen/qwen-audio-3.1-asr-flash`, CER 2 %: সমুদ্রপথে বিশাল সংখ্যায় মানুষ ও বহুল পরিমাণে পণ্য পরিবহনের জন্য জাহাজ ব্যবহার করাটাই সহজপায়।

### dialects: `dialects-0000` (19 s)

**Transcript:** না এটা খুব রিসেন্টলি হয়তোবা ভালো কিছু প্রোডাক্ট দিয়া এই কারণে ব্র্যান্ড হয়ে গেছে কিন্তু এটা আগে এতোটা পপুলার ছিলো না। আমি কখনো মানে টপ ব্র্যান বা টপ টেনের মধ্যে যারা থাকে, আমি কোনো দিনই ইলিয়নের নাম শুনি নাই। এই ফার্স্ট টাইম আমি দেখলাম যে লাইন ধরা শুরু হইছে। এইটা কেনো আসলে এইটা কি? হ্যাঁ এটাতো ভাইরাল হয়ে গেছে। একদম। না এইটা এইটা নিয়া হয়তোবা অনেক ব্লগাররা ব্লগ করছে যে তারা ইলিয়ানের

- `gemini/gemini-4-helium-audio`, CER 9 %: না এটা খুব রিসেন্টলি হয়তোবা ভালো কিছু প্রোডাক্ট দেয় এজন্য ব্র্যান্ড হয়ে গেছে কিন্তু এটা আগে এত পপুলার ছিল না।আমি কখনো মানে টপ ব্র্যান্ড বা টপ টেনের মধ্যে যারা থাকে আমি কখনো ইলিয়ানের নাম শুনি নাই ফার্স্ট টাইম আমি দেখলাম যে লাইন ধরা শুরু হয়েছে এটা কেন আসলে। হ্যাঁ এটা তো ভাইরাল হয়ে গেছে একদম। না এইটা এইটার নিয়া হয়তোবা অনেক ব্লগাররা ব্লগ করছে যে তারা ইলিয়ানের।
- `gemini/gemini-transcribe-1`, CER 6 %: না এটা খুব রিসেন্টলি হয়তোবা ভালো কিছু প্রোডাক্ট দেয় এই কারণে ব্র্যান্ড হয়ে গেছে কিন্তু এটা আগে এতটা পপুলার ছিল না। আমি তখন মানে টপ ব্র্যান্ড বা টপ টেন এর মধ্যে যারা থাকে আমি কোনদিন ইলিয়ানের নাম শুনি নাই। এই ফার্স্ট টাইম আমি দেখলাম যে লাইন ধরা শুরু হইছে এটা কেন আসলে? হ্যাঁ এটা তো ভাইরাল হয়ে গেছে একদম। না এটা এটা নিয়ে হয়তোবা অনেক ব্লগাররা ব্লগ করছে যে তারা ইলিয়ানের
- `openrouter/openai/gpt-4o-mini-transcribe`, CER 9 %: না এটা খুব রিসেন্টলি হয়তোবা ভালো কিছু প্রোডাক্ট দেয় এজন্য ব্র্যান্ড হয়ে গেছে । কিন্তু এটা আগে এতটা পপুলার ছিল না । আমি তখন মানে টপ ব্র্যান্ড বা টপ টেন এর মধ্যে যারা থাকে আমি কোনদিন ইলিয়নার নাম শুনি নাই । ফার্স্ট টাইম আমি দেখলাম যে লাইন ধরে শুরু হইছে । এটা কেন আসছে? হ্যাঁ এটা তো ভাইরাল হয়ে গেছে একদম । না এটা এইটা নিয়ে হয়তোবা অনেক ব্লগাররা ব্লগ করছে যে তারা ইলিয়নের
- `openrouter/openai/gpt-4o-transcribe`, CER 89 %: এটা নিয়ে হয়তো অনেক ব্লগার ব্লগ করেছে।
- `openrouter/qwen/qwen-audio-3.1-asr-flash`, CER 14 %: না এটা খুব রিসেন্টলি হয়তোবা ভালো কিছু প্রোডাক্ট দেখে কারণে ব্র্যান্ড হয়ে গেছে। কিন্তু এটা আগে এতটা পপুলার ছিল না। আমি তো এখনো মানে টপ ব্র্যান্ড বা টপ টিয়ারের মধ্যে যারা থাকে আমি কোনোরই এলিয়ানের নাম শুনিনি। এ ফার্স্ট টাইম আমি দেখলাম যে লাইন ধরে শুরুর সেটা কেন আসলি? এটা তো ভাইরাল হয়ে গেছে একদম। না এটা এটা নিয়া হয়তোবা অনেক ব্লগাররা ব্লগ করছে যে তারা এলিয়ানের

### code_switched: `code_switched-0000` (17 s)

**Transcript:** Once upon a time, Bangladeshi batters used to struggle to hit sixes. Then came Tawhid Hridoy. 3 fours, 5 SIXES.

- `gemini/gemini-4-helium-audio`, CER 11 %: Once upon a time, Bangladeshi batters used to struggle to hit sixes. Then came Towhid Hridoy, three fours, five sixes.
- `gemini/gemini-transcribe-1`, CER 11 %: Once upon a time Bangladeshi batters used to struggle to hit sixes. Then came Towhid Hridoy, three fours, five sixes.
- `openrouter/openai/gpt-4o-mini-transcribe`, CER 11 %: Once upon a time, Bangladeshi batters used to struggle to hit sixes. Then came Towhid Hridoy. Three fours, five sixes.
- `openrouter/openai/gpt-4o-transcribe`, CER 11 %: Once upon a time Bangladeshi batters used to struggle to hit sixes. Then came Towhid Hridoy. Three fours, five sixes.
- `openrouter/qwen/qwen-audio-3.1-asr-flash`, CER 11 %: Once upon a time, Bangladeshi batters used to struggle to hit sixes. Then came Towhid Hridoy: three fours, five sixes.

### call_centre_synthetic: `call_centre_synthetic-0002` (8 s)

**Transcript:** জানানোর জন্য ধন্যবাদ, আপনি কি অপ্রয়োজনীয় সাবস্ক্রিপশন বন্ধ করতে চান? প্রয়োজনে আমরা অভিযোগ নম্বর তৈরি করে দেব।

- `gemini/gemini-4-helium-audio`, CER 20 %: জানানোর জন্য ধন্যবাদ। আপনি কি অপ্রয়োজনীয় subscription বন্ধ করতে চান? প্রয়োজনে আমরা অভিযোগ নম্বর তৈরি করে দেবো।
- `gemini/gemini-transcribe-1`, CER 0 %: জানানোর জন্য ধন্যবাদ আপনি কি অপ্রয়োজনীয় সাবস্ক্রিপশন বন্ধ করতে চান? প্রয়োজনে আমরা অভিযোগ নম্বর তৈরি করে দেব।
- `openrouter/openai/gpt-4o-mini-transcribe`, CER 0 %: জানানোর জন্য ধন্যবাদ। আপনি কি অপ্রয়োজনীয় সাবস্ক্রিপশন বন্ধ করতে চান? প্রয়োজনে আমরা অভিযোগ নম্বর তৈরি করে দেব।
- `openrouter/openai/gpt-4o-transcribe`, CER 0 %: জানানোর জন্য ধন্যবাদ। আপনি কি অপ্রয়োজনীয় সাবস্ক্রিপশন বন্ধ করতে চান? প্রয়োজনে আমরা অভিযোগ নম্বর তৈরি করে দেব।
- `openrouter/qwen/qwen-audio-3.1-asr-flash`, CER 7 %: জানানোর জন্য ধন্যবাদ। আপনি কি অপ্ৰয়োজনীয় সাবস্ক্ৰিপ্শন বন্ধ করতে চান? প্রয়োজনে আমরা অভিজ্ঞ নম্বর তৈরি করে দেব।

