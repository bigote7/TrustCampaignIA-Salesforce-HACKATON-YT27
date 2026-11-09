const SVG = "http://www.w3.org/2000/svg";

function svgEl(tag, attrs) {
  const node = document.createElementNS(SVG, tag);
  Object.entries(attrs || {}).forEach(([key, value]) => {
    if (value != null) node.setAttribute(key, String(value));
  });
  return node;
}

function text(x, y, label, attrs) {
  const node = svgEl("text", Object.assign({ x: x, y: y, fill: "currentColor" }, attrs || {}));
  node.textContent = label;
  return node;
}

export function barChart(items, title) {
  const svg = svgEl("svg", {
    viewBox: "0 0 320 180",
    role: "img",
    "aria-label": title || "Histogramme",
  });
  if (!items.length) return svg;
  const max = Math.max(1, ...items.map((item) => item.value));
  const gap = 12;
  const left = 28;
  const width = (264 - gap * (items.length - 1)) / items.length;
  items.forEach((item, index) => {
    const height = (item.value / max) * 120;
    const x = left + index * (width + gap);
    const y = 148 - height;
    if (item.value > 0) {
      svg.append(svgEl("rect", {
        x: x,
        y: y,
        width: width,
        height: height,
        rx: 4,
        fill: item.color || "var(--accent)",
      }));
    }
    svg.append(text(x + width / 2, 168, item.label, { "text-anchor": "middle", "font-size": "11" }));
    svg.append(text(x + width / 2, y - 6, String(item.value), { "text-anchor": "middle", "font-size": "11" }));
  });
  return svg;
}

export function lineChart(points, title) {
  const svg = svgEl("svg", {
    viewBox: "0 0 320 180",
    role: "img",
    "aria-label": title || "Courbe",
  });
  if (!points.length) return svg;
  const max = Math.max(1, ...points.map((item) => item.value));
  const left = 20;
  const top = 16;
  const innerW = 280;
  const innerH = 130;
  const coords = points.map((item, index) => {
    const x = left + (points.length === 1 ? innerW / 2 : (index / (points.length - 1)) * innerW);
    const y = top + innerH - (item.value / max) * innerH;
    return { x: x, y: y, label: item.label, value: item.value };
  });
  const d = coords.map((point, index) => (index ? "L" : "M") + point.x.toFixed(1) + " " + point.y.toFixed(1)).join(" ");
  svg.append(svgEl("path", {
    d: d,
    fill: "none",
    stroke: "var(--accent)",
    "stroke-width": "2",
    "stroke-linejoin": "round",
    "stroke-linecap": "round",
  }));
  coords.forEach((point) => {
    svg.append(svgEl("circle", { cx: point.x, cy: point.y, r: 2.4, fill: "var(--accent-strong)" }));
  });
  svg.append(text(left, 172, points[0].label || "", { "font-size": "10", fill: "var(--muted)" }));
  svg.append(text(left + innerW, 172, points[points.length - 1].label || "", {
    "font-size": "10",
    fill: "var(--muted)",
    "text-anchor": "end",
  }));
  return svg;
}

export function ringChart(items, title) {
  const svg = svgEl("svg", {
    viewBox: "0 0 180 180",
    role: "img",
    "aria-label": title || "Anneau",
  });
  const total = items.reduce((sum, item) => sum + item.value, 0);
  const cx = 90;
  const cy = 90;
  const r = 62;
  const thickness = 18;
  if (!total) {
    svg.append(svgEl("circle", {
      cx: cx, cy: cy, r: r, fill: "none", stroke: "var(--line)", "stroke-width": thickness,
    }));
    svg.append(text(cx, cy + 4, "0", { "text-anchor": "middle", "font-size": "22", "font-weight": "700" }));
    return svg;
  }
  let angle = -Math.PI / 2;
  items.forEach((item) => {
    const slice = (item.value / total) * Math.PI * 2;
    const next = angle + slice;
    svg.append(svgEl("path", {
      d: donut(cx, cy, r, thickness, angle, next),
      fill: item.color || "var(--accent)",
    }));
    angle = next;
  });
  svg.append(text(cx, cy + 4, String(total), { "text-anchor": "middle", "font-size": "22", "font-weight": "700" }));
  return svg;
}

function donut(cx, cy, r, thickness, start, end) {
  const inner = r - thickness;
  const large = end - start > Math.PI ? 1 : 0;
  const outerStart = polar(cx, cy, r, start);
  const outerEnd = polar(cx, cy, r, end);
  const innerEnd = polar(cx, cy, inner, end);
  const innerStart = polar(cx, cy, inner, start);
  return [
    "M", outerStart[0], outerStart[1],
    "A", r, r, 0, large, 1, outerEnd[0], outerEnd[1],
    "L", innerEnd[0], innerEnd[1],
    "A", inner, inner, 0, large, 0, innerStart[0], innerStart[1],
    "Z",
  ].join(" ");
}

function polar(cx, cy, r, angle) {
  return [cx + r * Math.cos(angle), cy + r * Math.sin(angle)];
}
