import os
import time


def save_review_report(pr_id: int, report_markdown: str, output_dir: str = ".") -> str:
    filename = f"pr-review-{pr_id}-{int(time.time())}.md"
    filepath = os.path.join(os.path.abspath(output_dir), filename)

    os.makedirs(output_dir, exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(report_markdown)

    return filepath
