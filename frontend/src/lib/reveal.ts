const SELECTOR = "[data-reveal]";
const SHOWN = "is-shown";

function prefersReducedMotion(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function startReveal(root: HTMLElement = document.body): () => void {
  if (typeof IntersectionObserver === "undefined" || prefersReducedMotion()) {
    return () => undefined;
  }
  document.documentElement.classList.add("reveal-on");

  const intersection = new IntersectionObserver(
    (records) => {
      for (const record of records) {
        if (record.isIntersecting) {
          record.target.classList.add(SHOWN);
          intersection.unobserve(record.target);
        }
      }
    },
    { rootMargin: "0px 0px -6% 0px", threshold: 0.08 },
  );

  const watch = (element: Element) => {
    if (!element.classList.contains(SHOWN)) intersection.observe(element);
  };

  root.querySelectorAll(SELECTOR).forEach(watch);

  const mutations = new MutationObserver((records) => {
    for (const record of records) {
      record.addedNodes.forEach((node) => {
        if (!(node instanceof Element)) return;
        if (node.matches(SELECTOR)) watch(node);
        node.querySelectorAll(SELECTOR).forEach(watch);
      });
    }
  });
  mutations.observe(root, { childList: true, subtree: true });

  return () => {
    mutations.disconnect();
    intersection.disconnect();
    document.documentElement.classList.remove("reveal-on");
  };
}
