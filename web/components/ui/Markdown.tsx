import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

// What sources and the language model write is untrusted: words and tables only. A link or a
// picture could send what someone reads to another site, so neither is shown as one.
const ALLOWED = [
  "p",
  "strong",
  "em",
  "del",
  "ul",
  "ol",
  "li",
  "h1",
  "h2",
  "h3",
  "h4",
  "blockquote",
  "code",
  "pre",
  "br",
  "table",
  "thead",
  "tbody",
  "tr",
  "th",
  "td",
];

const COMPONENTS = {
  // The page has its own headings, so one inside a text is only a stronger line.
  ...Object.fromEntries(
    ["h1", "h2", "h3", "h4"].map((heading) => [
      heading,
      ({ children }: { children?: React.ReactNode }) => <p className="font-semibold">{children}</p>,
    ]),
  ),
  ul: ({ children }: { children?: React.ReactNode }) => (
    <ul className="list-disc pl-xl">{children}</ul>
  ),
  ol: ({ children }: { children?: React.ReactNode }) => (
    <ol className="list-decimal pl-xl">{children}</ol>
  ),
  table: ({ children }: { children?: React.ReactNode }) => (
    <div className="max-w-full overflow-x-auto">
      <table className="dense data-table">{children}</table>
    </div>
  ),
};

/** Text with simple formatting, from a source or from the assistant. */
export function Markdown({ children, className = "" }: { children: string; className?: string }) {
  return (
    <div className={`flex min-w-0 flex-col gap-md break-words ${className}`}>
      <ReactMarkdown
        skipHtml
        unwrapDisallowed
        allowedElements={ALLOWED}
        remarkPlugins={[remarkGfm]}
        components={COMPONENTS}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}
