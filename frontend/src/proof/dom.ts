/** Two small helpers for pages without React. Texts always go in as text, never as HTML. */

const SVG = 'http://www.w3.org/2000/svg'

export function el<Name extends keyof HTMLElementTagNameMap>(name: Name, className = '', ...content: (Node | string)[]): HTMLElementTagNameMap[Name] {
  const element = document.createElement(name)
  if (className) element.className = className
  element.append(...content)
  return element
}

export function shape(name: string, attributes: Record<string, string | number>, text = ''): SVGElement {
  const element = document.createElementNS(SVG, name)
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, String(value))
  if (text) element.textContent = text
  return element
}
