// Copy-to-clipboard for install commands. No trackers, no deps.
document.querySelectorAll('[data-copy]').forEach(function (el) {
  el.addEventListener('click', function () {
    var text = el.getAttribute('data-copy');
    var done = function () {
      var old = el.querySelector('.copied');
      if (old) old.remove();
      var s = document.createElement('span');
      s.className = 'copied';
      s.style.cssText = 'color:var(--signal);font-size:12px;margin-left:8px';
      s.textContent = 'copied';
      el.appendChild(s);
      setTimeout(function () { s.remove(); }, 1600);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, done);
    } else {
      var ta = document.createElement('textarea');
      ta.value = text; document.body.appendChild(ta);
      ta.select(); document.execCommand('copy'); ta.remove(); done();
    }
  });
});
