export const money = (value:string) => '$' + value.replace(/\B(?=(\d{3})+\.)/g,',')
export function sum(rows: {total:string}[]) {
  const cents = rows.reduce((n,w) => n + BigInt(w.total.replace('.','')), 0n)
  return money(String(cents / 100n) + '.' + String(cents % 100n).padStart(2,'0'))
}
