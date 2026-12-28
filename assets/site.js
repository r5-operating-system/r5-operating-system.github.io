// SPDX-FileCopyrightText: 2026 R5OS Contributors
// SPDX-License-Identifier: MIT

// Dark/Light switch, remembered between pages (the <head> sets it before drawing).
const setMode = m => {
	document.documentElement.classList.toggle('light', m === 'light');
	document.querySelectorAll('.mode button').forEach(b => b.classList.toggle('on', b.dataset.m === m));
	try { localStorage.r5mode = m; } catch (e) {}
	document.dispatchEvent(new Event('r5mode'));
};
document.querySelectorAll('.mode button').forEach(b => b.onclick = () => setMode(b.dataset.m));
setMode(document.documentElement.classList.contains('light') ? 'light' : 'dark');

// Phone menu
const menu = document.querySelector('.menu');
if (menu) menu.onclick = () => document.querySelector('nav').classList.toggle('open');

// Windows rise in as their scene scrolls into view
const io = new IntersectionObserver(es => es.forEach(e => e.target.classList.toggle('in', e.isIntersecting)), {threshold: .2});
document.querySelectorAll('.scene,.hero').forEach(s => { s.classList.add('reveal'); io.observe(s); });

// Make it yours: chips swap the screen picture
const screenImg = document.getElementById('screen');
if (screenImg) {
	const chips = document.querySelectorAll('.chips button');
	let cur = document.querySelector('.chips button.on');
	const paint = () => {
		const want = document.documentElement.classList.contains('light') ? cur.dataset.light : cur.dataset.dark;
		if (screenImg.getAttribute('src') === want) return;
		screenImg.style.opacity = 0;
		setTimeout(() => { screenImg.src = want; screenImg.style.opacity = 1; }, 200);
	};
	chips.forEach(b => b.onclick = () => {
		cur = b; chips.forEach(x => x.classList.toggle('on', x === b));
		document.getElementById('cap').textContent = b.dataset.cap; paint();
	});
	document.addEventListener('r5mode', paint);
	paint();
}

// Screenshots page: filter and enlarge
document.querySelectorAll('.tabs button').forEach(b => b.onclick = () => {
	document.querySelectorAll('.tabs button').forEach(x => x.classList.toggle('on', x === b));
	document.querySelectorAll('[data-tags]').forEach(f =>
		f.style.display = b.dataset.f === 'all' || f.dataset.tags.split(' ').includes(b.dataset.f) ? '' : 'none');
});
const box = document.querySelector('.box');
if (box) {
	const figs = [...document.querySelectorAll('.gallery figure')];
	let at = -1;
	const shown = () => figs.filter(f => f.style.display !== 'none');
	const open = f => {
		const light = document.documentElement.classList.contains('light');
		const img = f.querySelector(light ? '.l' : '.d') || f.querySelector('img');
		box.querySelector('img').src = img.src;
		box.querySelector('img').alt = img.alt;
		const cap = f.querySelector('figcaption');
		box.querySelector('figcaption').innerHTML = cap ? cap.innerHTML : '';
		at = figs.indexOf(f);
		box.classList.add('on');
	};
	const step = d => {
		const list = shown(), i = list.indexOf(figs[at]);
		if (list.length) open(list[(i + d + list.length) % list.length]);
	};
	const close = () => { box.classList.remove('on'); at = -1; };
	figs.forEach(f => f.onclick = () => open(f));
	box.querySelector('.prev').onclick = e => { e.stopPropagation(); step(-1); };
	box.querySelector('.next').onclick = e => { e.stopPropagation(); step(1); };
	box.querySelector('.close').onclick = e => { e.stopPropagation(); close(); };
	box.querySelector('figure').onclick = e => e.stopPropagation();
	box.onclick = close;
	document.addEventListener('keydown', e => {
		if (!box.classList.contains('on')) return;
		if (e.key === 'ArrowLeft') step(-1);
		else if (e.key === 'ArrowRight') step(1);
		else if (e.key === 'Escape') close();
		else return;
		e.preventDefault();
	});
	let x0 = null;
	box.addEventListener('touchstart', e => { x0 = e.touches[0].clientX; }, {passive: true});
	box.addEventListener('touchend', e => {
		if (x0 === null) return;
		const dx = e.changedTouches[0].clientX - x0; x0 = null;
		if (Math.abs(dx) > 50) step(dx < 0 ? 1 : -1);
	});
}

// We need you: the boot log types itself once it scrolls into view
const term = document.querySelector('.term .lines');
if (term) {
	const lines = [...term.children];
	new IntersectionObserver((e, o) => {
		if (!e[0].isIntersecting) return;
		o.disconnect();
		lines.forEach((l, i) => setTimeout(() => l.classList.add('on'), 300 + i * 650));
	}, {threshold: .4}).observe(term);
}

// Settings: one page after another while the scene is on screen; pointing at it holds the picture
const reel = document.querySelector('.reel');
if (reel && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
	const frames = [...reel.children];
	let at = 0, seen = false;
	new IntersectionObserver(e => { seen = e[e.length - 1].isIntersecting; }, {threshold: .3}).observe(reel);
	setInterval(() => {
		if (!seen || document.hidden || reel.matches(':hover')) return;
		const next = (at + 1) % frames.length;
		if (![...frames[next].children].every(i => i.complete)) return;
		frames[at].classList.remove('on');
		frames[at = next].classList.add('on');
	}, 2000);
}
