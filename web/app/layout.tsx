import "./style.css";
export const metadata = { title: "ShelfSignal AI | Retail operations" };
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
