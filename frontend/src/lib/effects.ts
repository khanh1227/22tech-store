/**
 * 22Tech Micro-interactions & Visual Effects Utilities
 */

export function triggerFlyToCart(sourceEl?: HTMLElement | null, imgSrc?: string | null) {
  if (typeof document === "undefined") return;
  const cartIcon = document.getElementById("header-cart-btn");
  if (!cartIcon || !sourceEl) return;

  const startRect = sourceEl.getBoundingClientRect();
  const endRect = cartIcon.getBoundingClientRect();

  const flyEl = document.createElement("div");
  flyEl.className = "flying-product-ghost";
  flyEl.style.left = `${startRect.left + startRect.width / 2 - 24}px`;
  flyEl.style.top = `${startRect.top + startRect.height / 2 - 24}px`;
  flyEl.style.width = "48px";
  flyEl.style.height = "48px";

  if (imgSrc) {
    flyEl.style.backgroundImage = `url("${imgSrc}")`;
    flyEl.style.backgroundSize = "cover";
    flyEl.style.backgroundPosition = "center";
  } else {
    flyEl.style.background = "var(--accent)";
  }

  document.body.appendChild(flyEl);

  // Trigger reflow
  void flyEl.offsetWidth;

  // Animate towards cart
  const deltaX = endRect.left + endRect.width / 2 - (startRect.left + startRect.width / 2);
  const deltaY = endRect.top + endRect.height / 2 - (startRect.top + startRect.height / 2);
  
  flyEl.style.transform = `translate(${deltaX}px, ${deltaY}px) scale(0.25) rotate(15deg)`;
  flyEl.style.opacity = "0.2";

  setTimeout(() => {
    flyEl.remove();
  }, 620);
}

export function handleCardTilt(e: React.MouseEvent<HTMLElement>) {
  const card = e.currentTarget;
  const rect = card.getBoundingClientRect();
  const x = e.clientX - rect.left;
  const y = e.clientY - rect.top;
  
  card.style.setProperty("--mouse-x", `${x}px`);
  card.style.setProperty("--mouse-y", `${y}px`);

  const centerX = rect.width / 2;
  const centerY = rect.height / 2;
  const rotateX = ((y - centerY) / centerY) * -5;
  const rotateY = ((x - centerX) / centerX) * 5;

  card.style.transform = `perspective(1000px) rotateX(${rotateX.toFixed(2)}deg) rotateY(${rotateY.toFixed(2)}deg) translateY(-4px)`;
}

export function resetCardTilt(e: React.MouseEvent<HTMLElement>) {
  const card = e.currentTarget;
  card.style.transform = "perspective(1000px) rotateX(0deg) rotateY(0deg) translateY(0)";
}
