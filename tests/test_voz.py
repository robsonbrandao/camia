"""Diagnóstico da voz (sem instalar nada).   python -m pytest tests -q"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

import voice  # noqa: E402


def test_sem_ffmpeg_diz_como_instalar(monkeypatch):
    monkeypatch.setattr(voice.shutil, "which", lambda nome: "/opt/homebrew/bin/brew" if nome == "brew" else None)
    monkeypatch.setattr(voice, "_PASTAS_BREW", [])
    falta = {d["item"]: d for d in voice.faltando()}
    ff = next(d for k, d in falta.items() if k.startswith("Programa ffmpeg"))
    assert ff["como_resolver"] == "No Terminal: brew install ffmpeg"
    assert not voice.whisper_disponivel()
    with pytest.raises(voice.FfmpegIndisponivel):
        voice.transcrever("nao_existe.wav")


def test_sem_homebrew_explica_o_homebrew(monkeypatch):
    monkeypatch.setattr(voice.shutil, "which", lambda nome: None)
    monkeypatch.setattr(voice, "_PASTAS_BREW", [])
    ff = voice.diagnostico()[0]
    assert not ff["ok"] and "brew.sh" in ff["como_resolver"]


def test_acha_ffmpeg_do_homebrew_fora_do_path(monkeypatch, tmp_path):
    (tmp_path / "ffmpeg").write_text("")
    monkeypatch.setattr(voice.shutil, "which", lambda nome: None)
    monkeypatch.setattr(voice, "_PASTAS_BREW", [str(tmp_path)])
    monkeypatch.setenv("PATH", "/usr/bin")
    assert voice.achar_ffmpeg() == str(tmp_path / "ffmpeg")
    assert voice.os.environ["PATH"].startswith(str(tmp_path))
