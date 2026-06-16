---
title: AI Code Explainer
emoji: 💻
colorFrom: blue
colorTo: indigo
sdk: gradio
sdk_version: 4.36.1
app_file: app.py
pinned: false
---

# 💻 AI Code Explainer

A simple, beginner-friendly Gradio web application that explains code. It uses Hugging Face's Qwen2.5-Coder-32B-Instruct model via the Hugging Face Router.

## Project Structure

```text
├── app.py
├── requirements.txt
└── README.md
```

## How to Deploy on Hugging Face Spaces

1. Go to [Hugging Face](https://huggingface.co/) and click **New Space**.
2. Name your space, select **Gradio** as the SDK, and set it to Public or Private.
3. Upload the project files (`app.py`, `requirements.txt`, `README.md`) directly or push via Git.
4. Go to **Settings** -> **Variables and Secrets**.
5. Add a new **Secret** named `HF_TOKEN` and set its value to your Hugging Face API token.
6. The Space will automatically build and start running!

## Local Development

1. Clone or download this directory.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Set your Hugging Face Token in a `.env` file or environment variable:
   ```env
   HF_TOKEN=your_huggingface_token_here
   ```
4. Run the app:
   ```bash
   python app.py
   ```
