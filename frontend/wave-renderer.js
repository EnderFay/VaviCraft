// Render the decorative wave away from the editor's main thread.
const cycle = 28_000;
const leftColors = [[126,106,255],[191,130,245],[116,142,251],[88,197,216]];
const rightColors = [[99,135,255],[91,200,220],[141,153,253],[173,127,233]];
let surface, context, anchors, strandCount;
let elapsed = 0, lastTime, lastFrame = -1, request = null, ready = false, fps = 30;

function tint(colors, progress) {
  const position = progress * colors.length;
  const index = Math.floor(position);
  const blend = position - index;
  const from = colors[index], to = colors[(index + 1) % colors.length];
  return 'rgb(' + from.map((channel, i) => Math.round(channel + (to[i] - channel) * blend)).join(',') + ')';
}

function draw() {
  const progress = (elapsed % cycle) / cycle;
  const phase = progress * 2 * Math.PI;
  const middle = (strandCount - 1) / 2;
  const points = anchors.map(([x, y, spacing, amplitude]) => {
    const angle = phase - x / 300;
    const crest = (1 + Math.cos(angle)) / 2;
    return {
      x,
      center: y + spacing * middle + amplitude * Math.sin(angle),
      // Reversing the strand spacing shows the back of the traveling fold.
      spacing: spacing * (1 - 1.6 * crest ** 4),
    };
  });
  const [start, a, b, c, d, e, f, g] = points;
  context.setTransform(surface.width / 1440, 0, 0, surface.height / 600, 0, 0);
  context.clearRect(0, 0, 1440, 600);
  const gradient = context.createLinearGradient(start.x, 0, g.x, 0);
  gradient.addColorStop(0, tint(leftColors, progress));
  gradient.addColorStop(.35, '#675aff00');
  gradient.addColorStop(.62, '#5270de00');
  gradient.addColorStop(1, tint(rightColors, progress));
  context.strokeStyle = gradient;
  context.lineWidth = .85;
  for (let line = 0; line < strandCount; line++) {
    const offset = line - middle;
    const y = point => point.center + offset * point.spacing;
    context.globalAlpha = .16 + line * .005;
    context.beginPath();
    context.moveTo(start.x, y(start));
    context.bezierCurveTo(a.x, y(a), b.x, y(b), c.x, y(c));
    context.bezierCurveTo(2 * c.x - b.x, 2 * y(c) - y(b), d.x, y(d), e.x, y(e));
    context.bezierCurveTo(2 * e.x - d.x, 2 * y(e) - y(d), f.x, y(f), g.x, y(g));
    context.stroke();
  }
  if (!ready) {
    ready = true;
    postMessage('ready');
  }
}

function frame(time) {
  if (lastTime !== undefined) elapsed += time - lastTime;
  lastTime = time;
  const frameNumber = Math.floor(elapsed * fps / 1000);
  if (frameNumber !== lastFrame) {
    draw();
    lastFrame = frameNumber;
  }
  request = requestAnimationFrame(frame);
}

onmessage = ({ data }) => {
  if (data.surface) {
    ({ surface, anchors, strandCount } = data);
    context = surface.getContext('2d');
    if (!context || typeof requestAnimationFrame !== 'function') postMessage('unavailable');
    return;
  }
  if (!context || typeof requestAnimationFrame !== 'function') return;
  const { active, width, height } = data;
  fps = data.fps;
  if (width && height && (width !== surface.width || height !== surface.height)) {
    surface.width = width;
    surface.height = height;
    draw();
    lastFrame = Math.floor(elapsed * fps / 1000);
  }
  if (active && request === null) {
    request = requestAnimationFrame(frame);
  } else if (!active && request !== null) {
    cancelAnimationFrame(request);
    request = null;
    lastTime = undefined;
  }
};
