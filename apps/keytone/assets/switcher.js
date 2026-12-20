const buttons = document.querySelectorAll('.choice button')
const screenImage = document.querySelector('#screen')
const explanation = document.querySelector('#explanation')
for (const button of buttons) {
  button.addEventListener('click', () => {
    for (const option of buttons) option.setAttribute('aria-pressed', String(button === option))
    screenImage.src = button.dataset.image
    screenImage.alt = button.dataset.description
    explanation.textContent = button.dataset.caption
  })
}
