"""舵机尺寸必须能回到 STEP 模型：JSON 与模型不许各说各话。"""

import time

import pytest

from lib.core import servo_step, step
from lib.core.schema import load_hardware

SERVOS = ["servo.mg90s", "servo.mg996r"]


@pytest.mark.parametrize("hw_id", SERVOS)
def test_hardware_matches_its_step_model(hw_id):
    hw = load_hardware(hw_id)
    model = servo_step.model_for(hw)
    assert servo_step.verify(hw, model, servo_step.frame_for(hw)) == []


@pytest.mark.parametrize("hw_id", SERVOS)
def test_derived_values_are_not_rounded_guesses(hw_id):
    """量的数都是模型上的真实值（有源文件就不许再出现 6.3/22.6 这种旧估值）。"""
    hw = load_hardware(hw_id)
    derived = servo_step.derive(servo_step.model_for(hw), servo_step.frame_for(hw))
    assert hw["envelope"] == derived["envelope"]
    assert hw["body"] == derived["body"]
    assert hw["shaft"]["dia"] == derived["shaft"]["dia"]
    assert hw["ears"]["z"] == derived["ears"]["z"]
    if derived.get("wire"):
        assert hw["wire"]["notch"] == derived["wire"]["notch"]


def test_drift_between_json_and_model_is_reported():
    hw = load_hardware("servo.mg90s")
    hw["body"]["h"] += 1.0
    issues = servo_step.verify(hw, servo_step.model_for(hw),
                               servo_step.frame_for(hw))
    assert any("body.h" in issue for issue in issues)


def test_changed_model_is_reported():
    hw = load_hardware("servo.mg90s")
    hw["source_model"]["sha256"] = "0" * 64
    issues = servo_step.verify(hw, servo_step.model_for(hw),
                               servo_step.frame_for(hw))
    assert any("sha256" in issue for issue in issues)


def test_reader_rejects_non_mm_models(tmp_path):
    bad = tmp_path / "inch.step"
    bad.write_text("ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\nENDSEC;\n",
                   encoding="latin-1")
    with pytest.raises(step.StepError):
        step.read(bad)


def test_step_files_stay_small_enough_to_parse_quickly():
    """读取器是纯标准库的；模型变大到读不动就该改方案，别让它悄悄拖慢回归。"""
    t0 = time.time()
    step.read(servo_step.model_for(load_hardware("servo.mg996r")).path)
    assert time.time() - t0 < 10.0
