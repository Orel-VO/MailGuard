// ==UserScript==
// @name         Message Shield · Gmail V3
// @namespace    message-shield.local
// @version      1.0.0
// @description  Локальная проверка открытого письма на спам.
// @match        https://mail.google.com/mail/*
// @noframes
// @run-at       document-idle
// @connect      127.0.0.1
// @grant        GM_xmlhttpRequest
// @grant        GM_registerMenuCommand
// @grant        GM_getValue
// @grant        GM_setValue
// ==/UserScript==

(() => {
    'use strict';

    const endpoint = 'http://127.0.0.1:8001/v1/predict';
    const percent = new Intl.NumberFormat('ru-RU', {style: 'percent', maximumFractionDigits: 1});
    const limit = 4096;
    const panels = new Map();
    const unavailable = 'Нет связи с Python API. Запустите start.cmd и разрешите доступ к 127.0.0.1.';

    function predict(message) {
        const key = GM_getValue('apiKey', '');
        return new Promise((resolve, reject) => {
            GM_xmlhttpRequest({
                method: 'POST',
                url: endpoint,
                anonymous: true,
                redirect: 'error',
                timeout: 10000,
                headers: {
                    'Content-Type': 'application/json',
                    ...(key ? {'X-API-Key': key} : {}),
                },
                data: JSON.stringify({message}),
                onerror: () => reject(new Error(unavailable)),
                ontimeout: () => reject(new Error(unavailable)),
                onload(response) {
                    if (response.status === 401) {
                        reject(new Error('Укажите ключ API в меню Tampermonkey → Message Shield.'));
                        return;
                    }
                    if (response.status !== 200) {
                        reject(new Error('Ошибка локального API: HTTP ' + response.status));
                        return;
                    }
                    try {
                        const result = JSON.parse(response.responseText);
                        const {label, spam_probability: score, threshold} = result;
                        if (![score, threshold].every(n => Number.isFinite(n) && n >= 0 && n <= 1) ||
                            label !== (score >= threshold ? 'SPAM' : 'HAM')) {
                            throw new Error();
                        }
                        resolve(result);
                    } catch {
                        reject(new Error('Неожиданный ответ локального API.'));
                    }
                },
            });
        });
    }

    async function check(text) {
        const chars = Array.from(text.trim());
        if (!chars.length) throw new Error('Нет текста для проверки.');
        const result = await predict(chars.slice(0, limit).join(''));
        const spam = result.label === 'SPAM';
        const title = spam ? 'Похоже на спам' : 'Ниже порога спама';
        const details = 'Оценка: ' + percent.format(result.spam_probability) +
            ' · Порог: ' + percent.format(result.threshold) +
            (chars.length > limit ? ' · Проверены первые 4096 символов' : '');
        return {spam, title, details};
    }

    function render(output, {spam, title, details}) {
        const badge = document.createElement('strong');
        badge.className = spam ? 'spam' : 'ham';
        badge.textContent = title;
        const score = document.createElement('span');
        score.textContent = details;
        output.replaceChildren(badge, score);
    }

    function messageText(body) {
        const scope = body.closest('.if') || body.closest('[role="main"]');
        const subjects = scope?.querySelectorAll('h2.hP') || [];
        const subject = subjects.length === 1 ? subjects[0].innerText.trim() : '';
        return [subject, body.innerText.trim()].filter(Boolean).join('\n');
    }

    function attach(body) {
        if (panels.get(body)?.isConnected || !body.getClientRects().length) return;
        if (body.closest('[contenteditable="true"]') || body.parentElement.closest('.a3s')) return;

        const host = document.createElement('div');
        const root = host.attachShadow({mode: 'closed'});
        const style = document.createElement('style');
        style.textContent = `
            :host { display:block; margin:8px 0 14px; font:14px/1.5 Arial,sans-serif; }
            button { border:1px solid #747775; border-radius:18px; padding:7px 14px;
                     background:#eef4ff; color:#174ea6; font:inherit; cursor:pointer; }
            button:disabled { opacity:.65; cursor:wait; }
            .result { margin-top:6px; white-space:normal; }
            strong { display:inline-block; padding:3px 9px; border-radius:6px; margin-right:10px; }
            span { font-size:13px; font-variant-numeric:tabular-nums; }
            .spam { color:#9b231c; background:#fce8e6; }
            .ham { color:#334155; background:#edf1f6; }
        `;
        const button = document.createElement('button');
        button.type = 'button';
        button.textContent = 'Проверить на спам';
        button.title = 'Отправить тему и видимый текст этого письма в локальный Message Shield (127.0.0.1).';
        const output = document.createElement('div');
        output.className = 'result';
        output.setAttribute('aria-live', 'polite');
        root.append(style, button, output);
        button.addEventListener('click', async event => {
            if (!event.isTrusted || button.disabled) return;
            event.stopPropagation();
            button.disabled = true;
            output.textContent = 'Проверяю локально…';
            try {
                const text = messageText(body);
                const result = await check(text);
                if (body.isConnected && text === messageText(body)) {
                    render(output, result);
                } else {
                    output.textContent = 'Текст изменился. Проверьте ещё раз.';
                }
            } catch (error) {
                output.textContent = error.message || unavailable;
            } finally {
                button.disabled = false;
            }
        });
        panels.set(body, host);
        body.before(host);
    }

    let scheduled = false;
    function refresh() {
        if (scheduled) return;
        scheduled = true;
        requestAnimationFrame(() => {
            scheduled = false;
            for (const [body, host] of panels) {
                if (!body.isConnected || !host.isConnected || host.parentNode !== body.parentNode ||
                    !body.getClientRects().length) {
                    host.remove();
                    panels.delete(body);
                }
            }
            document.querySelectorAll('[role="main"] .a3s, .adn .a3s').forEach(attach);
        });
    }

    GM_registerMenuCommand('Message Shield: проверить выделенный текст', async () => {
        const selection = window.getSelection()?.toString() || '';
        try {
            const {title, details} = await check(selection);
            window.alert(title + '\n' + details);
        } catch (error) {
            window.alert(error.message || unavailable);
        }
    });
    GM_registerMenuCommand('Message Shield: ключ локального API', () => {
        const key = window.prompt('Введите SPAM_API_KEY. Пустая строка удалит сохранённый ключ.');
        if (key !== null) GM_setValue('apiKey', key.trim());
    });

    new MutationObserver(refresh).observe(document.body, {
        childList: true, subtree: true, attributes: true, attributeFilter: ['class', 'style', 'hidden'],
    });
    refresh();
})();
