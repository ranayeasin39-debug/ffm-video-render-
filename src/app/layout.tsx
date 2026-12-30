import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AI Motion-Graphics Video Studio",
  description: "Automated Next.js + Remotion + Gemini + Pixabay/Coverr short video generator",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="antialiased bg-[#060911] text-[#f4f7fb] min-h-screen">
        {children}
      </body>
    </html>
  );
}
