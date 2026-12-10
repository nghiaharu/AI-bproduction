"""Gemini 3.8 TTS via Vertex GenerateContent, separate from Cloud Text-to-Speech."""

from __future__ import annotations
import base64
import os
from datetime import date
from io import BytesIO
import re
import wave
from pathlib import Path
from tools.provider_pricing import PriceQuoteRequired

from tools.base_tool import (
    BaseTool,
    ToolTier,
    ToolRuntime,
    ToolStability,
    ToolStatus,
    ToolResult,
    ResourceProfile,
)


MODEL = "gemini-3.8-flash-tts"


class GeminiTTS(BaseTool):
    name = "gemini_tts"
    capability = "tts"
    provider = "gemini"
    tier = ToolTier.VOICE
    runtime = ToolRuntime.API
    stability = ToolStability.BETA
    agent_skills = ["provider-model-refresh"]
    install_instructions = "Configure a Google Cloud project and Vertex OAuth credentials."
    capabilities = ["text_to_speech", "multi_speaker"]
    supports = {"multi_speaker": True, "style_control": True}
    best_for = ["Expressive single-speaker narration and directed dialogue"]
    resource_profile = ResourceProfile(network_required=True)
    idempotency_key_fields = [
        "model_id",
        "text",
        "voice_id",
        "style",
        "turns",
        "speakers",
    ]
    input_schema = {
        "type": "object",
        "properties": {
            "operation": {
                "type": "string",
                "enum": ["generate", "list_voices"],
                "default": "generate",
            },
            "model_id": {
                "type": "string",
                "enum": [MODEL],
                "default": MODEL,
            },
            "text": {"type": "string", "minLength": 1},
            "voice_id": {"type": "string", "default": "Kore"},
            "style": {"type": "string"},
            "turns": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "required": ["speaker", "text"],
                    "properties": {
                        "speaker": {"type": "string"},
                        "text": {"type": "string", "minLength": 1},
                        "style": {"type": "string"},
                    },
                    "additionalProperties": False,
                },
            },
            "speakers": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "required": ["speaker", "voice"],
                    "properties": {
                        "speaker": {"type": "string"},
                        "voice": {"type": "string"},
                    },
                    "additionalProperties": False,
                },
            },
            "output_path": {"type": "string"},
        },
    }

    def get_status(self):
        from workshop.vertex import get_settings

        return ToolStatus.AVAILABLE if get_settings().get("project") else ToolStatus.UNAVAILABLE

    def estimate_cost(self, inputs):
        if inputs.get("operation") == "list_voices":
            return 0.0
        text_rate, audio_rate = (0.5, 9) if date.today() < date(2027, 1, 1) else (1, 18)
        raise PriceQuoteRequired(
            f"Gemini 3.8 Flash TTS · Global · ${text_rate:g}/1M token văn bản và "
            f"${audio_rate:g}/1M token audio. Tổng phí phụ thuộc độ dài bản thu thực tế."
        )

    def build_request(self, inputs):
        from jsonschema import validate

        validate(inputs, self.input_schema)
        if bool(inputs.get("text")) == bool(inputs.get("turns")):
            raise ValueError("Provide text or turns, exclusively")
        if inputs.get("turns"):
            turns = inputs["turns"]
            speakers = inputs.get("speakers", [])
            names = {speaker["speaker"] for speaker in speakers}
            if len(speakers) != 2 or len(names) != 2 or any(turn["speaker"] not in names for turn in turns):
                raise ValueError("Configure exactly two distinct speaker voices for dialogue")
            speech = {"multiSpeakerVoiceConfig": {"speakerVoiceConfigs": [
                {"speaker": row["speaker"], "voiceConfig": {"voice": row["voice"]}}
                for row in speakers
            ]}}
        else:
            turns = [{"text": inputs["text"], "style": inputs.get("style")}]
            speech = {"voiceConfig": {"voice": inputs.get("voice_id", "Kore")}}
        parts = [{"text": turn["text"], "speechMetadata": {
            key: turn[key] for key in ("speaker", "style") if turn.get(key)
        }} for turn in turns]
        return {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": speech},
        }

    def execute(self, inputs):
        try:
            if inputs.get("operation") == "list_voices":
                from tools.provider_jobs import request_json

                key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
                if not key:
                    raise ValueError(
                        "Voice library discovery requires a Gemini API key"
                    )
                voices = request_json(
                    "GET",
                    "https://generativelanguage.googleapis.com/v1beta/voices",
                    headers={"x-goog-api-key": key},
                )
                return ToolResult(success=True, data=voices)
            path = Path(inputs.get("output_path", "gemini_tts.wav"))
            if path.suffix.lower() != ".wav":
                raise ValueError(
                    "This adapter requests WAV; output_path must end in .wav"
                )
            from workshop import vertex

            request = self.build_request(inputs)
            client = vertex.VertexClient(vertex.get_settings())
            route = (f"{vertex.GLOBAL}/v1/projects/{client.project}/locations/global"
                     f"/publishers/google/models/{MODEL}:generateContent")
            response = client.call("POST", route, request, submit=True, timeout=180)
            candidates = response.get("candidates", [])
            if not candidates or candidates[0].get("finishReason") != "STOP":
                reason = candidates[0].get("finishReason") if candidates else "no candidate"
                raise ValueError(f"Gemini TTS chưa hoàn thành bản thu ({reason}).")
            blocks = [part["inlineData"] for part in candidates[0].get("content", {}).get("parts", [])
                      if part.get("inlineData", {}).get("mimeType", "").lower().startswith("audio/")]
            if not blocks:
                raise ValueError("Gemini TTS không trả âm thanh.")
            chunks = [base64.b64decode(block["data"], validate=True) for block in blocks]
            if len(chunks) == 1 and chunks[0].startswith(b"RIFF"):
                data = chunks[0]
                with wave.open(BytesIO(data)) as wav:
                    if len(wav.readframes(wav.getnframes())) != wav.getnframes() * wav.getsampwidth() * wav.getnchannels():
                        raise ValueError("Tệp WAV từ Gemini TTS bị thiếu dữ liệu.")
            else:
                mime = blocks[0]["mimeType"].lower()
                if not mime.startswith(("audio/l16", "audio/pcm")) or any(
                    block["mimeType"].lower() != mime for block in blocks
                ):
                    raise ValueError("Gemini TTS trả định dạng âm thanh không đồng nhất.")
                rate = re.search(r"rate=(\d+)", mime)
                pcm = b"".join(chunks)
                if not pcm or len(pcm) % 2:
                    raise ValueError("Dữ liệu PCM từ Gemini TTS không đầy đủ.")
                output = BytesIO()
                with wave.open(output, "wb") as wav:
                    wav.setparams((1, 2, int(rate[1]) if rate else 24000, 0, "NONE", "not compressed"))
                    wav.writeframes(pcm)
                data = output.getvalue()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return ToolResult(
                success=True,
                data={
                    "provider": self.provider,
                    "model": MODEL,
                    "output": str(path),
                    "format": "wav",
                    "cost_status": "unquoted",
                },
                artifacts=[str(path)],
                cost_usd=None,
                model=MODEL,
            )
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))
