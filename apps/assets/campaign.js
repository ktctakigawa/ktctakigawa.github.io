// The static links attribute downloads to the web when JS or a known source is absent.
(() => {
  const sources = new URLSearchParams(location.search).getAll('src')
  if (sources.length !== 1 || !['x', 'instagram', 'tiktok'].includes(sources[0])) return

  const source = sources[0]
  const site = new URL('../', document.currentScript.src)
  for (const link of document.querySelectorAll('a[href]:not([href^="#"])')) {
    const url = new URL(link.href)
    if (url.origin === 'https://apps.apple.com') {
      const campaign = url.searchParams.get('ct')
      if (campaign !== 'kt-web' && campaign !== 'tt-web') continue
      url.searchParams.set('ct', campaign.replace('web', source))
    } else if (url.href.startsWith(site.href) && url.pathname.endsWith('/') && !url.search) {
      // Pass only the allowlisted source, never the rest of the landing URL.
      url.searchParams.set('src', source)
    } else {
      continue
    }
    link.href = url.href
  }
})()
