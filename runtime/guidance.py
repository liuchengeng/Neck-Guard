from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GuidanceHint:
    id: str
    title: str
    severity: str
    source_view: str
    current_problem: str
    action_instruction: str
    done_check: str
    short_action: str
    priority: int


@dataclass(frozen=True)
class GuidanceTemplate:
    id: str
    title: str
    source_view: str
    current_problem: str
    action_instruction: str
    done_check: str
    short_action: str
    priority: int


GUIDANCE_TEMPLATES: dict[str, GuidanceTemplate] = {
    "side.craniovertebral_angle_deg": GuidanceTemplate(
        id="forward_head",
        title="Forward head posture",
        source_view="Side view",
        current_problem="Your head is drifting forward instead of staying stacked over your shoulder.",
        action_instruction="Gently glide your head back and lightly tuck your chin without looking up.",
        done_check="Your ear moves closer to the line above your shoulder and stays steady for 2 seconds.",
        short_action="Glide your head back and lightly tuck your chin",
        priority=1,
    ),
    "side.forward_head_ratio": GuidanceTemplate(
        id="forward_head",
        title="Forward head posture",
        source_view="Side view",
        current_problem="The front-back offset between your ear and shoulder has increased.",
        action_instruction="Move your head slightly back until your ear is closer to your shoulder line.",
        done_check="Your ear and shoulder look closer to one vertical line for 2 seconds.",
        short_action="Move your head slightly back",
        priority=1,
    ),
    "side.head_pitch_deg": GuidanceTemplate(
        id="head_down",
        title="Looking down too much",
        source_view="Side view",
        current_problem="Your head is angled downward, which keeps your neck working.",
        action_instruction="Raise your gaze slightly and bring the screen closer to eye level.",
        done_check="Your chin is no longer pressed downward and your neck angle stays relaxed for 2 seconds.",
        short_action="Raise your gaze and avoid looking down",
        priority=1,
    ),
    "side.chin_forward_ratio": GuidanceTemplate(
        id="chin_forward",
        title="Chin poking forward",
        source_view="Side view",
        current_problem="Your chin is pushing forward, which can keep the front of your neck tense.",
        action_instruction="Lightly draw your chin back and lengthen through the back of your head.",
        done_check="Your chin no longer pokes forward and stays steady for 2 seconds.",
        short_action="Lightly draw your chin back",
        priority=1,
    ),
    "front.shoulder_raise_ratio": GuidanceTemplate(
        id="shoulder_tension",
        title="Raised or tense shoulders",
        source_view="Front view",
        current_problem="Your shoulders are lifting, which keeps your neck and shoulders tense.",
        action_instruction="Exhale, let both shoulders drop, and avoid holding your arms up unnecessarily.",
        done_check="Your shoulders sit farther from your ears and stay naturally lowered for 2 seconds.",
        short_action="Relax both shoulders downward",
        priority=2,
    ),
    "side.neck_compaction_ratio": GuidanceTemplate(
        id="shoulder_tension",
        title="Raised or tense shoulders",
        source_view="Side view",
        current_problem="The space between your ear and shoulder is compressed, like shrugging or shortening your neck.",
        action_instruction="Relax your shoulder away from your ear while keeping your head from pushing forward.",
        done_check="The ear-to-shoulder space opens up and stays steady for 2 seconds.",
        short_action="Relax your shoulder and avoid shortening your neck",
        priority=2,
    ),
    "front.shoulder_slope_deg": GuidanceTemplate(
        id="uneven_shoulders",
        title="Uneven shoulders",
        source_view="Front view",
        current_problem="Your left and right shoulders are not level, so one side is compensating.",
        action_instruction="Relax both shoulders and bring them closer to the same height.",
        done_check="Both shoulders look closer to level and stay steady for 2 seconds.",
        short_action="Relax both shoulders and level them",
        priority=2,
    ),
    "front.trunk_lateral_deg": GuidanceTemplate(
        id="trunk_lateral",
        title="Side leaning",
        source_view="Front view",
        current_problem="Your body is leaning to one side, which shifts load into your neck and shoulders.",
        action_instruction="Sit back to the center of the chair and stack your head, shoulders, and torso.",
        done_check="Your shoulder center returns above your hip center and stays steady for 2 seconds.",
        short_action="Sit back to the center",
        priority=3,
    ),
    "side.trunk_forward_deg": GuidanceTemplate(
        id="trunk_forward",
        title="Forward trunk lean",
        source_view="Side view",
        current_problem="Your upper body is drifting forward and pulling your shoulders and neck with it.",
        action_instruction="Lengthen your back, open your chest slightly, and bring your shoulders over your hips.",
        done_check="Your shoulders stop drifting forward and stay steady for 2 seconds.",
        short_action="Sit your upper body slightly back",
        priority=3,
    ),
    "front.head_tilt_deg": GuidanceTemplate(
        id="head_tilt",
        title="Head tilt",
        source_view="Front view",
        current_problem="Your head is tilted, so both sides of your neck are loaded unevenly.",
        action_instruction="Straighten your head until both eyes are closer to level.",
        done_check="The eye line looks more horizontal and stays steady for 2 seconds.",
        short_action="Straighten your head",
        priority=4,
    ),
    "front.head_lateral_shift_ratio": GuidanceTemplate(
        id="head_shift",
        title="Head shifted to one side",
        source_view="Front view",
        current_problem="Your head has moved away from your body midline.",
        action_instruction="Bring your nose and chin back toward the center of your chest.",
        done_check="Your head returns between both shoulders and stays steady for 2 seconds.",
        short_action="Bring your head back to center",
        priority=4,
    ),
}


def build_guidance_hint(metric_key: str, severity: str) -> GuidanceHint | None:
    template = GUIDANCE_TEMPLATES.get(metric_key)
    if template is None:
        return None

    return GuidanceHint(
        id=template.id,
        title=template.title,
        severity=severity,
        source_view=template.source_view,
        current_problem=template.current_problem,
        action_instruction=template.action_instruction,
        done_check=template.done_check,
        short_action=template.short_action,
        priority=template.priority,
    )


def guidance_priority(metric_key: str) -> int:
    template = GUIDANCE_TEMPLATES.get(metric_key)
    if template is None:
        return 999
    return template.priority
