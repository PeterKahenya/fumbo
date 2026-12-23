import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { Logo } from "@/components/ui/Logo";

it.each([false, true])(
  "the logo is named Fumbo and takes the text colour (mark only: %s)",
  (markOnly) => {
    render(<Logo markOnly={markOnly} />);

    const logo = screen.getByRole("img", { name: "Fumbo" });
    expect(logo.outerHTML).toContain("currentColor");
  },
);

it("the mark alone is narrower than the full logo", () => {
  const { container } = render(
    <>
      <Logo />
      <Logo markOnly />
    </>,
  );
  const [full, mark] = [...container.querySelectorAll("svg")].map((svg) => {
    const [, , width = 0, height = 1] = (svg.getAttribute("viewBox") ?? "").split(" ").map(Number);
    return width / height;
  });
  expect(full).toBeGreaterThan(mark ?? Infinity);
});
