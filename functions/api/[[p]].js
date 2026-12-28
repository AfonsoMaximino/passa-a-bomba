// No Cloudflare Pages, as salas ficam no Worker passa-a-bomba (ligação JOGO).
export const onRequest = ({ request, env }) => env.JOGO.fetch(request);
