const switcher = document.querySelector('.switcher')
const buttons = Array.from(switcher.querySelectorAll('.choice button'))
const screenImage = document.querySelector('#screen')
const explanation = document.querySelector('#explanation')
const demo = document.querySelector('#demo')
const playLabel = demo.textContent
const sequence = [buttons[0], buttons[2], buttons[3]]
let timer

function showScreen(button) {
  for (const option of buttons) option.setAttribute('aria-pressed', String(button === option))
  screenImage.src = button.dataset.image
  screenImage.alt = button.dataset.description
  explanation.textContent = button.dataset.caption
}

function stopDemo() {
  clearInterval(timer)
  timer = undefined
  demo.setAttribute('aria-pressed', 'false')
  demo.textContent = playLabel
}

for (const button of buttons) {
  button.addEventListener('click', () => {
    stopDemo()
    showScreen(button)
  })
}

demo.addEventListener('click', () => {
  if (timer !== undefined) {
    stopDemo()
    return
  }
  let index = 0
  demo.setAttribute('aria-pressed', 'true')
  demo.textContent = 'デモを停止'
  showScreen(sequence[index])
  timer = setInterval(() => {
    index += 1
    if (index === sequence.length) stopDemo()
    else showScreen(sequence[index])
  }, 5000)
})
document.addEventListener('visibilitychange', () => {
  if (document.hidden) stopDemo()
})
switcher.hidden = false
demo.parentElement.hidden = false
