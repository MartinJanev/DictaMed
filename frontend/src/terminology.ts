// Local spelling suggestions only. Never send the transcript to a taxonomy service.
export const vocabulary = [
  {
    taxId: 287, scientific: "Pseudomonas aeruginosa",
    forms: ["псеудомонас аерогиноса", "псевдомонас аеругиноза", "псеудомонас аеругиноза"],
  },
  { taxId: 562, scientific: "Escherichia coli", forms: ["ешерихија коли"] },
  { taxId: 1280, scientific: "Staphylococcus aureus", forms: ["стафилококус ауреус"] },
];

export type Mention = {
  start: number;
  original: string;
  before: string;
  after: string;
  term: typeof vocabulary[number];
};

export function mentions(text: string): Mention[] {
  const results: Mention[] = [];
  for (const term of vocabulary) {
    for (const form of [...term.forms, term.scientific]) {
      const words = form.split(" ").join("[ \\t]+");
      const pattern = new RegExp("(?<![\\p{L}\\p{M}\\p{N}_])" + words + "(?![\\p{L}\\p{M}\\p{N}_])", "giu");
      for (const match of text.matchAll(pattern)) {
        const start = match.index!;
        const left = text.slice(0, start).split(/[.!?\n]/u).pop() ?? "";
        const right = text.slice(start + match[0].length).match(/^[^.!?\n]*[.!?]?/u)?.[0] ?? "";
        results.push({ start, original: match[0], before: left.trimStart(), after: right, term });
      }
    }
  }
  return results.sort((a, b) => a.start - b.start);
}
