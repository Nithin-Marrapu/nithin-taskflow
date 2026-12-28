/**
 * Visual effects: click sparkles, confetti, confetti rain and gold bursts.
 *
 * Everything here is plain DOM + the browser's Web Animations API
 * (`element.animate(...)`), so React doesn't re-render for every particle and
 * no library is needed. Each particle removes itself when its animation ends.
 *
 * On / off:
 *   - The ✨ button in the top bar calls setEffectsEnabled(true/false).
 *   - The choice is saved in the browser; it sets <html data-fx="on|off">,
 *     which CSS uses to switch the decorative CSS animations too.
 *   - If the computer is set to "reduce motion", effects start switched off.
 */

const FX_KEY = "taskflow_effects";

// Particle colours. Festive mode uses Christmas red, green and gold; the normal
// look uses the theme's accent and status colours, read from the CSS variables.
const FESTIVE_COLORS = ["#ef4444", "#22c55e", "#f5c542", "#ffffff", "#b91c1c", "#15803d"];

/** The colours to use right now (they follow the theme and the 🎄 switch). */
function currentColors() {
  if (document.documentElement.dataset.season === "festive") return FESTIVE_COLORS;
  const css = getComputedStyle(document.body);
  const names = ["--accent", "--green", "--blue", "--amber", "--text"];
  const colors = names.map((name) => css.getPropertyValue(name).trim()).filter(Boolean);
  // The two colours of the logo gradient, so confetti matches the brand.
  return colors.length ? [...colors, "#ff2d55", "#ff7a00"] : FESTIVE_COLORS;
}

// ---------------------------------------------------------------------------
// On / off
// ---------------------------------------------------------------------------

/** True if the user prefers less motion (an operating-system setting). */
function prefersReducedMotion() {
  return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
}

/** Are effects switched on? (saved choice, else on unless the OS asks for less motion) */
export function effectsEnabled() {
  try {
    const saved = localStorage.getItem(FX_KEY);
    if (saved === "on" || saved === "off") return saved === "on";
  } catch {
    // Storage blocked: fall back to the OS setting.
  }
  return !prefersReducedMotion();
}

/** Switch effects on or off, remember it, and tell the CSS. */
export function setEffectsEnabled(on) {
  document.documentElement.dataset.fx = on ? "on" : "off";
  try {
    localStorage.setItem(FX_KEY, on ? "on" : "off");
  } catch {
    // Not saved, but it still applies now.
  }
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

/** One shared, click-through layer on top of the page that holds all particles. */
function layer() {
  let element = document.getElementById("fx-layer");
  if (!element) {
    element = document.createElement("div");
    element.id = "fx-layer";
    document.body.appendChild(element);
  }
  return element;
}

const random = (min, max) => min + Math.random() * (max - min);
const pick = (items) => items[Math.floor(Math.random() * items.length)];

/**
 * Create one particle at (x, y), run its keyframes, then remove it.
 * `className` decides its shape (streak, dot, star, confetti piece) in CSS.
 */
function spawn(x, y, className, keyframes, options, style = {}) {
  const particle = document.createElement("span");
  particle.className = `fx ${className}`;
  particle.style.left = `${x}px`;
  particle.style.top = `${y}px`;
  Object.assign(particle.style, style);
  layer().appendChild(particle);
  const animation = particle.animate(keyframes, { fill: "forwards", ...options });
  animation.onfinish = () => particle.remove();
  return particle;
}

// ---------------------------------------------------------------------------
// Effects
// ---------------------------------------------------------------------------

/**
 * Small burst for every click: an expanding ring + motion-blurred streaks + a few stars.
 * Streaks are stretched along their direction and blurred, which reads as "motion blur".
 */
export function sparkle(x, y) {
  if (!effectsEnabled()) return;

  // Expanding ring.
  spawn(x, y, "fx-ring", [
    { transform: "translate(-50%, -50%) scale(0.2)", opacity: 0.9 },
    { transform: "translate(-50%, -50%) scale(2.6)", opacity: 0 },
  ], { duration: 550, easing: "cubic-bezier(.2,.8,.2,1)" });

  // Streaks flying outward, rotated to point the way they move.
  const streaks = 10;
  for (let i = 0; i < streaks; i += 1) {
    const angle = (Math.PI * 2 * i) / streaks + random(-0.25, 0.25);
    const distance = random(34, 70);
    const degrees = (angle * 180) / Math.PI;
    spawn(x, y, "fx-streak", [
      { transform: `translate(-50%, -50%) rotate(${degrees}deg) translateX(0) scaleX(0.4)`, opacity: 1 },
      { transform: `translate(-50%, -50%) rotate(${degrees}deg) translateX(${distance * 0.6}px) scaleX(1.6)`, opacity: 1, offset: 0.4 },
      { transform: `translate(-50%, -50%) rotate(${degrees}deg) translateX(${distance}px) scaleX(0.2)`, opacity: 0 },
    ], { duration: random(450, 650), easing: "cubic-bezier(.15,.85,.3,1)" }, { background: pick(currentColors()) });
  }

  // A few twinkling stars.
  for (let i = 0; i < 4; i += 1) {
    const dx = random(-40, 40);
    const dy = random(-50, 10);
    spawn(x, y, "fx-star", [
      { transform: "translate(-50%, -50%) scale(0) rotate(0deg)", opacity: 1 },
      { transform: `translate(calc(-50% + ${dx}px), calc(-50% + ${dy}px)) scale(1.2) rotate(90deg)`, opacity: 1, offset: 0.5 },
      { transform: `translate(calc(-50% + ${dx * 1.2}px), calc(-50% + ${dy + 20}px)) scale(0) rotate(180deg)`, opacity: 0 },
    ], { duration: random(600, 800), easing: "ease-out" }, { color: pick(currentColors()) });
  }
}

/** Big confetti explosion at (x, y): pieces shoot up and out, then fall with gravity and spin. */
export function confetti(x, y, count = 90) {
  if (!effectsEnabled()) return;
  for (let i = 0; i < count; i += 1) {
    const angle = random(-Math.PI, 0); // upward half-circle
    const power = random(120, 340);
    const dx = Math.cos(angle) * power;
    const peak = Math.sin(angle) * power; // negative = up
    const fall = random(260, 520);
    const spin = random(-720, 720);
    spawn(x, y, "fx-confetti", [
      { transform: "translate(-50%, -50%) rotate(0deg)", opacity: 1, filter: "blur(1.5px)" },
      { transform: `translate(calc(-50% + ${dx * 0.7}px), calc(-50% + ${peak}px)) rotate(${spin * 0.4}deg)`, opacity: 1, filter: "blur(0px)", offset: 0.35 },
      { transform: `translate(calc(-50% + ${dx}px), calc(-50% + ${peak + fall}px)) rotate(${spin}deg)`, opacity: 0 },
    ], { duration: random(1300, 2100), easing: "cubic-bezier(.2,.6,.4,1)" }, {
      background: pick(currentColors()),
      width: `${random(6, 11)}px`,
      height: `${random(10, 16)}px`,
      borderRadius: Math.random() > 0.6 ? "50%" : "2px",
    });
  }
}

/** Confetti raining over the whole screen, plus a banner message (used when a project hits 100%). */
export function confettiRain(message = "Project complete! 🎉") {
  if (!effectsEnabled()) return;
  const width = window.innerWidth;
  for (let i = 0; i < 160; i += 1) {
    const x = random(0, width);
    const sway = random(-120, 120);
    spawn(x, -20, "fx-confetti", [
      { transform: "translate(0, 0) rotate(0deg)", opacity: 1 },
      { transform: `translate(${sway}px, ${window.innerHeight + 40}px) rotate(${random(-900, 900)}deg)`, opacity: 0.9 },
    ], { duration: random(2200, 4200), delay: random(0, 1200), easing: "cubic-bezier(.3,.1,.5,1)" }, {
      background: pick(currentColors()),
      width: `${random(6, 10)}px`,
      height: `${random(10, 16)}px`,
    });
  }
  // Banner that zooms in out of a blur, waits, then fades away.
  spawn(width / 2, window.innerHeight * 0.32, "fx-banner", [
    { transform: "translate(-50%, -50%) scale(0.6)", opacity: 0, filter: "blur(12px)" },
    { transform: "translate(-50%, -50%) scale(1.05)", opacity: 1, filter: "blur(0px)", offset: 0.15 },
    { transform: "translate(-50%, -50%) scale(1)", opacity: 1, offset: 0.8 },
    { transform: "translate(-50%, -60%) scale(0.95)", opacity: 0, filter: "blur(6px)" },
  ], { duration: 3200, easing: "ease-out" }).textContent = message;
}

/** A shower of gold sparkles around an element (the #1 card on the leaderboard). */
export function goldBurst(element) {
  if (!effectsEnabled() || !element) return;
  const box = element.getBoundingClientRect();
  for (let i = 0; i < 40; i += 1) {
    const x = random(box.left, box.right);
    const y = box.top + random(-10, 20);
    spawn(x, y, "fx-star fx-gold", [
      { transform: "translate(-50%, -50%) scale(0)", opacity: 0 },
      { transform: "translate(-50%, -50%) scale(1.1)", opacity: 1, offset: 0.2 },
      { transform: `translate(calc(-50% + ${random(-30, 30)}px), calc(-50% + ${random(80, 180)}px)) scale(0.3) rotate(160deg)`, opacity: 0 },
    ], { duration: random(1200, 2000), delay: random(0, 900), easing: "ease-in" });
  }
}

/** Confetti from the centre of an element (e.g. the dropdown or column where a task was completed). */
export function confettiFrom(element) {
  if (!element) return;
  const box = element.getBoundingClientRect();
  confetti(box.left + box.width / 2, box.top + box.height / 2);
}

// ---------------------------------------------------------------------------
// Start-up
// ---------------------------------------------------------------------------

/**
 * Call once when the app starts: apply the saved on/off choice and add the
 * click-sparkle listener. Typing into inputs doesn't sparkle (that would be annoying).
 */
export function installEffects() {
  document.documentElement.dataset.fx = effectsEnabled() ? "on" : "off";
  document.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return; // left click / touch only
    if (event.target.closest?.("input, textarea, select, [data-no-fx]")) return;
    sparkle(event.clientX, event.clientY);
  });
}
