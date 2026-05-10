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
        title="头前伸",
        source_view="侧视",
        current_problem="你的头在往前探，耳朵没有回到肩膀正上方。",
        action_instruction="把头轻轻往后收一点，下巴微收，不要仰头。",
        done_check="看到耳朵更接近肩膀正上方，并稳定保持 2 秒。",
        short_action="把头往后收一点，下巴微收",
        priority=1,
    ),
    "side.forward_head_ratio": GuidanceTemplate(
        id="forward_head",
        title="头前伸",
        source_view="侧视",
        current_problem="你的头在往前探，耳朵和肩膀之间的前后偏移变大了。",
        action_instruction="把头往后收一点，让耳朵回到肩膀正上方附近。",
        done_check="看到耳朵和肩膀更接近一条竖线，并保持 2 秒。",
        short_action="把头往后收一点",
        priority=1,
    ),
    "side.head_pitch_deg": GuidanceTemplate(
        id="head_down",
        title="低头过多",
        source_view="侧视",
        current_problem="你的头压得有点低，颈部正在持续用力。",
        action_instruction="把视线抬高一点，让屏幕更接近眼平线，下巴不要往下压。",
        done_check="看到下巴不再明显下压，颈部角度放松并保持 2 秒。",
        short_action="把视线抬高一点，别再低头",
        priority=1,
    ),
    "side.chin_forward_ratio": GuidanceTemplate(
        id="chin_forward",
        title="下巴前探",
        source_view="侧视",
        current_problem="你的下巴在往前顶，容易让颈前侧持续紧张。",
        action_instruction="下巴轻轻回收一点，后脑勺向上延展，不要猛缩脖子。",
        done_check="看到下巴不再明显前顶，并稳定保持 2 秒。",
        short_action="把下巴轻轻回收一点",
        priority=1,
    ),
    "front.shoulder_raise_ratio": GuidanceTemplate(
        id="shoulder_tension",
        title="耸肩 / 肩膀紧张",
        source_view="前视",
        current_problem="你的肩膀有点抬高，肩颈在持续绷紧。",
        action_instruction="先呼气放松，再把双肩轻轻放下，让手臂不要一直悬空用力。",
        done_check="看到肩膀离耳朵更远，并保持自然下沉 2 秒。",
        short_action="放松双肩，让肩膀往下沉",
        priority=2,
    ),
    "side.neck_compaction_ratio": GuidanceTemplate(
        id="shoulder_tension",
        title="耸肩 / 肩膀紧张",
        source_view="侧视",
        current_problem="你的肩颈空间被压缩了，像是在缩脖子或偷偷耸肩。",
        action_instruction="放松肩膀，让肩膀远离耳朵，同时保持头不要往前顶。",
        done_check="看到耳朵和肩膀之间更舒展，并保持 2 秒。",
        short_action="放松肩膀，别缩脖子",
        priority=2,
    ),
    "front.shoulder_slope_deg": GuidanceTemplate(
        id="uneven_shoulders",
        title="高低肩",
        source_view="前视",
        current_problem="你的左右肩高度不一致，一侧正在持续代偿用力。",
        action_instruction="放松双肩，让两边肩膀回到更接近同一高度，避免单侧顶高。",
        done_check="看到两侧肩膀更接近水平，并保持 2 秒。",
        short_action="放松双肩，让肩膀回平",
        priority=2,
    ),
    "front.trunk_lateral_deg": GuidanceTemplate(
        id="trunk_lateral",
        title="身体侧倾",
        source_view="前视",
        current_problem="你的身体在向一侧偏，久了会把压力转移到肩颈。",
        action_instruction="把身体坐回椅子中间，让头、肩、躯干重新回到一条中线。",
        done_check="看到肩膀中线回到髋部上方，并保持 2 秒。",
        short_action="把身体坐回中间",
        priority=3,
    ),
    "side.trunk_forward_deg": GuidanceTemplate(
        id="trunk_forward",
        title="身体前倾",
        source_view="侧视",
        current_problem="你的上半身有点往前冲，肩颈会被一起带着紧张。",
        action_instruction="背部拉长，胸口微打开，让肩膀回到髋部正上方附近。",
        done_check="看到肩膀不再一直往前冲，并保持 2 秒。",
        short_action="把上半身坐回去一点",
        priority=3,
    ),
    "front.head_tilt_deg": GuidanceTemplate(
        id="head_tilt",
        title="头歪",
        source_view="前视",
        current_problem="你的头有点歪，颈部两侧受力不均。",
        action_instruction="把头扶正一点，让双眼回到更接近水平的位置。",
        done_check="看到双眼连线更平，并保持 2 秒。",
        short_action="把头扶正一点",
        priority=4,
    ),
    "front.head_lateral_shift_ratio": GuidanceTemplate(
        id="head_shift",
        title="头偏向一侧",
        source_view="前视",
        current_problem="你的头偏离了身体中线，颈部正在向一侧代偿。",
        action_instruction="让鼻尖和下巴回到身体中线，对准胸口中间位置。",
        done_check="看到头部回到双肩中间，并保持 2 秒。",
        short_action="让头回到身体中线",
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
