// Bomba: só passa mensagens entre a TV e os telemóveis. As regras correm na TV. Nada fica guardado além da sala, que expira.
import { DurableObject } from 'cloudflare:workers';
const L = 'BCDFGHJKLMNPRSTVXZ', HORAS = 6;
const rnd = n => crypto.getRandomValues(new Uint32Array(n));
const json = (o, status = 200) => new Response(JSON.stringify(o), { status, headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' } });

export default {
  async fetch(req, env) {
    const u = new URL(req.url);
    if (u.pathname === '/api/sala' && req.method === 'POST') {
      if (req.headers.get('Origin') !== u.origin) return json({ erro: 'origem' }, 403);
      for (let k = 0; k < 6; k++) {
        const c = [...rnd(4)].map(x => L[x % L.length]).join(''), t = crypto.randomUUID();
        if (await env.SALAS.get(env.SALAS.idFromName(c)).abrir(t)) return json({ c, t });
      }
      return json({ erro: 'cheio' }, 503);
    }
    const m = u.pathname.match(/^\/ws\/([A-Z]{4})$/);
    if (m && req.headers.get('Upgrade') === 'websocket') {
      if (req.headers.get('Origin') !== u.origin) return json({ erro: 'origem' }, 403);
      return env.SALAS.get(env.SALAS.idFromName(m[1])).fetch(req);
    }
    return m || u.pathname.startsWith('/api/') ? json({ erro: 'não existe' }, 404) : env.ASSETS.fetch(req);
  }
};

export class Sala extends DurableObject {
  async abrir(t) {
    if (await this.ctx.storage.get('t')) return false;
    await this.ctx.storage.put('t', t);
    await this.ctx.storage.setAlarm(Date.now() + HORAS * 36e5);
    return true;
  }
  async alarm() {
    for (const w of this.ctx.getWebSockets()) w.close(4000, 'fim');
    await this.ctx.storage.deleteAll();
  }
  tv() { return this.ctx.getWebSockets('tv')[0]; }
  async fetch(req) {
    const q = new URL(req.url).searchParams, t = await this.ctx.storage.get('t'), [a, b] = Object.values(new WebSocketPair());
    const no = (c, r) => { b.accept(); b.close(c, r); return new Response(null, { status: 101, webSocket: a }); };
    if (!t) return no(4004, 'sala');
    if (q.has('t')) {
      if (q.get('t') !== t) return no(4003, 'chave');
      for (const w of this.ctx.getWebSockets('tv')) w.close(4001, 'outra');
      this.ctx.acceptWebSocket(b, ['tv']); b.serializeAttachment({ tv: 1 });
      for (const w of this.ctx.getWebSockets('p')) b.send(JSON.stringify({ de: w.deserializeAttachment().id, on: 1 }));
    } else {
      const id = q.get('p') || '';
      if (!/^[\w-]{8,40}$/.test(id)) return no(4003, 'id');
      for (const w of this.ctx.getWebSockets('p:' + id)) { w.serializeAttachment({ id, velho: 1 }); w.close(4001, 'outra'); }
      if (this.ctx.getWebSockets('p').length > 14) return no(4005, 'cheia');
      this.ctx.acceptWebSocket(b, ['p', 'p:' + id]); b.serializeAttachment({ id });
      this.tv()?.send(JSON.stringify({ de: id, on: 1 }));
    }
    return new Response(null, { status: 101, webSocket: a });
  }
  webSocketMessage(ws, d) {
    if (typeof d !== 'string') return;
    const at = ws.deserializeAttachment();
    if (d === 'ping') return ws.send('pong');
    if (at.tv) {
      if (d.length > 2e4) return;
      let m; try { m = JSON.parse(d); } catch { return; }
      if (typeof m?.p === 'string') for (const w of this.ctx.getWebSockets('p:' + m.p)) try { w.send(JSON.stringify(m.m)); } catch {}
    } else {
      if (d.length > 400) return;
      let m; try { m = JSON.parse(d); } catch { return; }
      try { this.tv()?.send(JSON.stringify({ de: at.id, m })); } catch {}
    }
  }
  webSocketClose(ws) {
    const at = ws.deserializeAttachment();
    if (at?.id && !at.velho) try { this.tv()?.send(JSON.stringify({ de: at.id, on: 0 })); } catch {}
  }
}
