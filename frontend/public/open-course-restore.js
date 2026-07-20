(() => {
  "use strict";

  const courseware = {
    "deep-learning": [
      "01-tensor-shape.html",
      "02-operator-compose.html",
      "03-forward-pass.html",
      "04-loss-scalar.html",
      "05-backward-grad.html",
      "06-optimizer-update.html",
      "07-data-loader.html",
      "08-training-loop.html",
      "09-checkpoint.html",
      "10-linear-layer.html",
      "11-script-refactor.html",
      "12-experiment-report.html",
    ],
    database: [
      "01-er-modeling.html",
      "02-er-to-tables.html",
      "03-constraints.html",
      "04-select-filter.html",
      "05-join-aggregate.html",
      "06-window-functions.html",
      "07-explain-plan.html",
      "08-btree-index.html",
      "09-slow-query.html",
      "10-transaction-isolation.html",
      "11-api-design.html",
      "12-backup-restore.html",
    ],
    "os-kernel": [
      "01-boot-sequence.html",
      "02-trap-syscall.html",
      "03-add-syscall.html",
      "04-process-states.html",
      "05-cpu-scheduler.html",
      "06-context-switch.html",
      "07-vm-layout.html",
      "08-page-table-walk.html",
      "09-page-fault.html",
      "10-file-descriptor.html",
      "11-path-resolution.html",
      "12-device-io.html",
    ],
    "computational-thinking": [
      "01-problem-boundary.html",
      "02-abstract-model.html",
      "03-subtask-breakdown.html",
      "04-loop-state.html",
      "05-branch-decision.html",
      "06-state-machine.html",
      "07-recursion-stack.html",
      "08-bfs-vs-dfs.html",
      "09-pruning.html",
      "10-debug-trace.html",
      "11-error-classify.html",
      "12-analogy-transfer.html",
    ],
    "software-engineering": [
      "01-user-scenario.html",
      "02-feature-scope.html",
      "03-acceptance-criteria.html",
      "04-interaction-flow.html",
      "05-module-boundary.html",
      "06-api-data-model.html",
      "07-repo-structure.html",
      "08-test-matrix.html",
      "09-deploy-reproduce.html",
      "10-team-contribution.html",
      "11-report-reading.html",
      "12-class-review.html",
    ],
    "ai-infra": [
      "01-operator-abstract.html",
      "02-memory-access.html",
      "03-parallel-exec.html",
      "04-compute-graph.html",
      "05-operator-fusion.html",
      "06-graph-rewrite.html",
      "07-data-parallel.html",
      "08-allreduce-ring.html",
      "09-comm-bottleneck.html",
      "10-performance-metrics.html",
      "11-profiling-hotspot.html",
      "12-optimization-report.html",
    ],
  };

  const overlayId = "open-course-restored-lesson";

  function readLessonRoute() {
    const parts = window.location.hash.replace(/^#\/?/, "").split("/");
    if (parts[0] !== "open-course" || parts[1] !== "lesson") return null;

    const courseId = parts[2];
    const chapterIndex = Number(parts[3]);
    const lessonIndex = Number(parts[4]);
    const pages = courseware[courseId];
    if (
      !pages ||
      !Number.isInteger(chapterIndex) ||
      !Number.isInteger(lessonIndex) ||
      chapterIndex < 0 ||
      chapterIndex > 3 ||
      lessonIndex < 0 ||
      lessonIndex > 2
    ) {
      return null;
    }

    const page = pages[chapterIndex * 3 + lessonIndex];
    return {
      courseId,
      chapterIndex,
      pageUrl: `/open-course-lessons/${courseId}/pages/${page}`,
    };
  }

  function removeOverlay() {
    document.getElementById(overlayId)?.remove();
  }

  function showLesson() {
    const route = readLessonRoute();
    if (!route) {
      removeOverlay();
      return;
    }

    removeOverlay();
    const overlay = document.createElement("section");
    overlay.id = overlayId;
    overlay.setAttribute("aria-label", "开源课堂原始课件");
    overlay.style.cssText = [
      "position:fixed",
      "inset:0",
      "z-index:2147483647",
      "display:flex",
      "flex-direction:column",
      "background:#101419",
    ].join(";");

    const toolbar = document.createElement("div");
    toolbar.style.cssText = [
      "height:48px",
      "flex:0 0 48px",
      "display:flex",
      "align-items:center",
      "gap:12px",
      "padding:0 16px",
      "background:#17202a",
      "color:#f4f7fa",
      "font:14px/1.4 -apple-system,BlinkMacSystemFont,'Segoe UI','Microsoft YaHei',sans-serif",
      "box-shadow:0 1px 0 rgba(255,255,255,.12)",
    ].join(";");

    const back = document.createElement("button");
    back.type = "button";
    back.textContent = "← 返回章节";
    back.style.cssText = "border:0;border-radius:6px;padding:7px 12px;background:#e8eef5;color:#17202a;cursor:pointer";
    back.addEventListener("click", () => {
      window.location.hash = `#/open-course/chapter/${route.courseId}/${route.chapterIndex}/0`;
    });

    const title = document.createElement("strong");
    title.textContent = "开源课堂 · 原始交互课件";
    title.style.flex = "1";

    const fullScreen = document.createElement("a");
    fullScreen.href = route.pageUrl;
    fullScreen.target = "_blank";
    fullScreen.rel = "noreferrer";
    fullScreen.textContent = "新窗口打开";
    fullScreen.style.cssText = "color:#8fd3ff;text-decoration:none";

    const frame = document.createElement("iframe");
    frame.src = route.pageUrl;
    frame.title = "开源课堂原始交互课件";
    frame.style.cssText = "width:100%;min-height:0;flex:1;border:0;background:#fff";

    toolbar.append(back, title, fullScreen);
    overlay.append(toolbar, frame);
    document.body.append(overlay);
  }

  window.addEventListener("hashchange", showLesson);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", showLesson, { once: true });
  } else {
    showLesson();
  }
})();
