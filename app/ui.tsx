import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { cva } from "class-variance-authority";
import { twMerge } from "tailwind-merge";
import { ComponentProps } from "react";
const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 rounded-full font-semibold transition-colors disabled:opacity-50",
  {
    variants: {
      variant: {
        default: "bg-[#ee5427] text-white hover:bg-[#d94118] px-5 py-3",
        outline:
          "border border-stone-200 bg-white hover:bg-orange-50 px-4 py-2",
        ghost: "hover:bg-stone-100 p-2",
      },
    },
    defaultVariants: { variant: "default" },
  },
);
export function Button({
  className,
  variant,
  ...props
}: ComponentProps<"button"> & { variant?: "default" | "outline" | "ghost" }) {
  return (
    <button
      className={twMerge(buttonVariants({ variant }), className)}
      {...props}
    />
  );
}
export function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: React.ReactNode;
}) {
  return (
    <Dialog.Root open onOpenChange={close}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-black/35 z-30" />
        <Dialog.Content aria-describedby={undefined} className="modal">
          <Dialog.Title>{title}</Dialog.Title>
          <Dialog.Close aria-label="Close" className="absolute top-6 right-6">
            <X />
          </Dialog.Close>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
export function Genie({ size = 50 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 100 100"
      fill="none"
      aria-hidden
    >
      <path
        fill="#f45625"
        d="M48 12C25 12 10 30 10 51c0 16 9 29 23 34 12 5 32 4 48-1 6-2 8-5 3-9l-6-7c6-8 8-19 5-30C79 22 66 12 48 12Z"
      />
      <path
        d="M32 46v7m26-7v7"
        stroke="white"
        strokeWidth="6"
        strokeLinecap="round"
      />
      <path
        d="M37 62q8 9 17 0"
        stroke="white"
        strokeWidth="4"
        strokeLinecap="round"
      />
      <path
        d="M79 0Q77 17 60 19q17 2 19 19 3-17 20-19Q82 17 79 0"
        fill="#ffb320"
        stroke="#fff9f2"
        strokeWidth="3"
      />
    </svg>
  );
}
export function Bag() {
  return (
    <svg viewBox="0 0 180 148" width="156" aria-hidden>
      <ellipse cx="91" cy="133" rx="56" ry="6" fill="#f4e7d6" />
      <g
        transform="rotate(-7 90 80)"
        strokeLinejoin="round"
        strokeLinecap="round"
        strokeWidth="2.5"
        stroke="#623e27"
      >
        <path d="M78 58C76 8 113 15 112 56" fill="none" />
        <path d="M57 48h72l8 80H51Z" fill="#eb994a" />
        <path d="M51 48h67l-5 80H40Z" fill="#ffd89b" />
        <path
          d="M118 48l8 67 11 13m-24 0 13-13M67 54C65 8 103 9 101 54"
          fill="none"
        />
        <path d="M67 82v6m27-6v6m-21 7q6 6 13 0" strokeWidth="3" fill="none" />
        <path d="M56 92h7m32 0h7" stroke="#fa9461" strokeWidth="5" />
      </g>
      <path
        d="M31 34l3 9 9 3-9 3-3 9-3-9-9-3 9-3zm109 26 3 7 7 3-7 3-3 7-3-7-7-3 7-3z"
        fill="#f7ae23"
      />
      <path
        d="M32 76l-9-3m13-4-5-8m110-33 7-8m-3 18 12-2"
        stroke="#f46a36"
        strokeWidth="3"
        strokeLinecap="round"
      />
    </svg>
  );
}
