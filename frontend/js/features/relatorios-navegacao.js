import { BASE } from "../config/ranking.js";

export function diaDaUrl(url) {
  const dia = url.searchParams.get("dia");
  if (!dia || !/^\d{4}-\d{2}-\d{2}$/.test(dia) || dia.startsWith("0000")) return null;
  const data = new Date(dia);
  return Number.isFinite(+data) && data.toISOString().slice(0, 10) === dia ? dia : null;
}

export function urlRelatorio(tipo, dia) {
  const url = new URL("relatorios/", BASE);
  url.search = new URLSearchParams({ tipo, dia });
  return url.href;
}

export function urlRanking(dia) {
  const url = new URL(BASE);
  if (dia) url.searchParams.set("dia", dia);
  return url.href;
}
