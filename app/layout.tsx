import "@fontsource-variable/dm-sans";
import "@fontsource-variable/plus-jakarta-sans";
import "./globals.css";
export const metadata = {
  title: "Twiggy Genie · Food assistant",
  description: "Find a meal, build your cart and track your order.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
