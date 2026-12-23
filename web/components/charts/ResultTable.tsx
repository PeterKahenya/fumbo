import type { QueryResult } from "@/lib/types/widgets";
import { formatValue, isFigure } from "@/lib/utils/values";

/** The answer to a query, as rows. */
export function ResultTable({ title, result }: { title: string; result: QueryResult }) {
  const { columns, rows } = result;
  const classOf = (index: number) => (isFigure(columns[index]!) ? "num" : undefined);
  return (
    <div className="min-h-0 flex-1 overflow-auto">
      <table aria-label={title} className="dense data-table">
        <thead>
          <tr>
            {columns.map((column, index) => (
              <th key={index} scope="col" className={classOf(index)}>
                {column.title}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, place) => (
            <tr key={place}>
              {row.map((value, index) => (
                <td key={index} className={classOf(index)}>
                  {formatValue(value, columns[index])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
