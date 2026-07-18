from __future__ import annotations

import re
from html import escape
from io import BytesIO

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.text.text import TextFrame
from pptx.util import Inches, Pt

from app.schemas.learning_resources import LearningResourceBundle


class LearningResourceExportService:
    def narration_text(self, bundle: LearningResourceBundle) -> str:
        explanation = next(
            (item for item in bundle.resources if item.resource_type == "explanation"),
            bundle.resources[0],
        )
        plain_content = re.sub(r"[`#>*_\-]", " ", explanation.content_markdown)
        plain_content = re.sub(r"\s+", " ", plain_content).strip()
        return (
            f"欢迎学习{bundle.course_name}。本次主题是{bundle.topic}。"
            f"学习目标是{bundle.learning_goal}。{explanation.summary}。"
            f"下面进入核心讲解。{plain_content[:1800]}"
        )

    def mind_map_svg(self, bundle: LearningResourceBundle) -> bytes:
        mind_map = next(
            (item for item in bundle.resources if item.resource_type == "mind_map"),
            None,
        )
        if mind_map is None:
            raise ValueError("资源包不包含思维导图")
        labels = self._outline_labels(mind_map.content_markdown)
        labels = labels[:8] or ["核心概念", "处理流程", "实践任务", "质量评测"]
        width, height = 1200, max(640, 150 + len(labels) * 72)
        root_y = height // 2
        nodes = [
            '<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
            "<defs><linearGradient id=\"bg\" x1=\"0\" y1=\"0\" x2=\"1\" y2=\"1\">"
            '<stop offset="0" stop-color="#07111f"/><stop offset="1" stop-color="#102a43"/>'
            "</linearGradient></defs>",
            f'<rect width="{width}" height="{height}" rx="28" fill="url(#bg)"/>',
            '<text x="60" y="70" fill="#7dd3fc" font-size="24" '
            'font-family="Microsoft YaHei, sans-serif">智创 Agent · 个性化知识导图</text>',
            f'<rect x="120" y="{root_y - 48}" width="360" height="96" rx="20" '
            'fill="#0ea5e9" opacity="0.95"/>',
            f'<text x="300" y="{root_y + 8}" text-anchor="middle" fill="#ffffff" '
            f'font-size="27" font-weight="700" font-family="Microsoft YaHei, sans-serif">'
            f"{escape(bundle.topic[:22])}</text>",
        ]
        start_y = 120
        for index, label in enumerate(labels):
            y = start_y + index * 72
            color = "#34d399" if index % 2 == 0 else "#a78bfa"
            nodes.extend(
                [
                    f'<path d="M 480 {root_y} C 580 {root_y}, 590 {y}, 680 {y}" '
                    f'stroke="{color}" stroke-width="3" fill="none" opacity="0.85"/>',
                    f'<circle cx="680" cy="{y}" r="7" fill="{color}"/>',
                    f'<rect x="700" y="{y - 25}" width="410" height="50" rx="13" '
                    'fill="#172b3f" stroke="'
                    f'{color}" stroke-width="2"/>',
                    f'<text x="720" y="{y + 7}" fill="#e5f3ff" font-size="18" '
                    f'font-family="Microsoft YaHei, sans-serif">{escape(label[:34])}</text>',
                ]
            )
        nodes.append(
            '<text x="60" y="' + str(height - 36) + '" fill="#94a3b8" font-size="14" '
            'font-family="Microsoft YaHei, sans-serif">AI生成 · 请结合课程资料与教师意见复核</text>'
        )
        nodes.append("</svg>")
        return "".join(nodes).encode("utf-8")

    def presentation_pptx(self, bundle: LearningResourceBundle) -> bytes:
        presentation = Presentation()
        presentation.slide_width = Inches(13.333)
        presentation.slide_height = Inches(7.5)
        self._add_title_slide(presentation, bundle)
        self._add_overview_slide(presentation, bundle)
        for resource in bundle.resources:
            self._add_resource_slide(presentation, resource.title, resource.content_markdown)
        self._add_review_slide(presentation, bundle)
        output = BytesIO()
        presentation.save(output)
        return output.getvalue()

    def _outline_labels(self, markdown: str) -> list[str]:
        labels: list[str] = []
        for line in markdown.splitlines():
            normalized = re.sub(r"^[\s#>*+\-\d.]+", "", line).strip()
            if normalized and len(normalized) >= 2:
                labels.append(normalized)
        return list(dict.fromkeys(labels))

    def _add_title_slide(
        self,
        presentation: Presentation,
        bundle: LearningResourceBundle,
    ) -> None:
        slide = presentation.slides.add_slide(presentation.slide_layouts[0])
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = RGBColor(7, 17, 31)
        slide.shapes.title.text = bundle.topic
        subtitle = slide.placeholders[1]
        subtitle.text = (
            f"{bundle.course_name}\n{bundle.learning_goal}\n"
            f"个性化资源包 V{bundle.version} · {bundle.generation_provider}"
        )
        self._style_text_frame(slide.shapes.title.text_frame, 30, RGBColor(125, 211, 252))
        self._style_text_frame(subtitle.text_frame, 18, RGBColor(203, 213, 225))

    def _add_overview_slide(
        self,
        presentation: Presentation,
        bundle: LearningResourceBundle,
    ) -> None:
        title = "画像依据与学习路径"
        lines = [*bundle.personalization_basis[:8]]
        if bundle.path_binding:
            lines.append(
                f"路径节点：第 {bundle.path_binding.week} 周 · "
                f"{bundle.path_binding.task_title}"
            )
        self._add_bullet_slide(presentation, title, lines)

    def _add_resource_slide(
        self,
        presentation: Presentation,
        title: str,
        markdown: str,
    ) -> None:
        lines = [
            re.sub(r"^[\s#>*+\-]+", "", line).strip()
            for line in markdown.splitlines()
        ]
        self._add_bullet_slide(
            presentation,
            title,
            [line[:110] for line in lines if line][:10],
        )

    def _add_review_slide(
        self,
        presentation: Presentation,
        bundle: LearningResourceBundle,
    ) -> None:
        lines = [
            f"可信审校：{'通过' if bundle.safety_review.passed else '需要复核'}",
            f"模型审校轮次：{bundle.safety_review.review_rounds}",
            f"引用与安全检查：{'；'.join(bundle.safety_review.checks[:5])}",
            f"审核状态：{bundle.review_status}",
            "本课件由 AI 生成，知识性结论以引用资料和教师审核为准。",
        ]
        self._add_bullet_slide(presentation, "可信审校与使用说明", lines)

    def _add_bullet_slide(
        self,
        presentation: Presentation,
        title: str,
        lines: list[str],
    ) -> None:
        slide = presentation.slides.add_slide(presentation.slide_layouts[1])
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = RGBColor(10, 25, 43)
        slide.shapes.title.text = title
        self._style_text_frame(slide.shapes.title.text_frame, 26, RGBColor(125, 211, 252))
        frame = slide.placeholders[1].text_frame
        frame.clear()
        for index, line in enumerate(lines or ["暂无内容"]):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            paragraph.text = line
            paragraph.level = 0
            paragraph.font.name = "Microsoft YaHei"
            paragraph.font.size = Pt(17)
            paragraph.font.color.rgb = RGBColor(226, 232, 240)
            paragraph.space_after = Pt(9)

    def _style_text_frame(
        self,
        frame: TextFrame,
        size: int,
        color: RGBColor,
    ) -> None:
        for paragraph in frame.paragraphs:
            paragraph.alignment = PP_ALIGN.LEFT
            for run in paragraph.runs:
                run.font.name = "Microsoft YaHei"
                run.font.size = Pt(size)
                run.font.color.rgb = color
