document.getElementById('send-btn').onclick = async () => {
    const text = document.getElementById('query-input').value;
    if (!text) return;

    const btn = document.getElementById('send-btn');
    btn.disabled = true;
    btn.textContent = 'Invio...';

    try {
        const res = await fetch('/api/query/', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({text: text})
        });
        const data = await res.json();
        document.getElementById('response').innerHTML = 
            `<strong>Risposta:</strong> ${data.answer}\n\n<strong>Sorgenti:</strong> ${data.sources.join(', ')}\n\n<strong>Refs:</strong> ${data.references || 'N/A'}`;
    } catch (err) {
        document.getElementById('response').innerHTML = `Errore: ${err}`;
    }

    btn.disabled = false;
    btn.textContent = 'Invia Query';
};
