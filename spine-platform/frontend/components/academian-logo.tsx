import { useId } from "react";

export function AcademianLogo({ className }: { className?: string }) {
  const uid = useId();
  const gradA = `${uid}-a`;
  const gradB = `${uid}-b`;
  const gradC = `${uid}-c`;
  return (
    <svg
      viewBox="0 0 37 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <path
        fillRule="evenodd"
        clipRule="evenodd"
        d="M0.19851 33.4204L8.18775 17.5152C8.04903 18.3274 8.3929 19.1733 9.11274 19.6487L18.0827 25.574L2.76022 35.6956C1.245 36.6967 -0.616607 35.0432 0.19851 33.4204Z"
        fill={`url(#${gradA})`}
      />
      <path
        fillRule="evenodd"
        clipRule="evenodd"
        d="M27.9777 17.5153C28.1164 18.3275 27.7726 19.1733 27.0527 19.6487L18.0827 25.574L33.4052 35.6956C34.9204 36.6967 36.782 35.0431 35.9669 33.4204L27.9777 17.5153Z"
        fill={`url(#${gradB})`}
      />
      <path
        d="M16.0038 1.95481L16.506 0.968532C16.8344 0.323709 17.4583 0.0011255 18.0827 0C18.707 0.0011255 19.3311 0.323709 19.6593 0.968532L20.1586 1.94875L27.9777 17.5153C28.1164 18.3275 27.7726 19.1733 27.0527 19.6487L18.0827 25.574L9.11274 19.6487C8.3929 19.1733 8.04903 18.3274 8.18775 17.5152L16.0038 1.95481Z"
        fill={`url(#${gradC})`}
      />
      <defs>
        <linearGradient
          id={gradA}
          x1="2.72803"
          y1="21.1361"
          x2="-3.13992"
          y2="22.6425"
          gradientUnits="userSpaceOnUse"
        >
          <stop stopColor="#AFFC78" />
          <stop offset="0.701923" stopColor="#06EAB6" />
        </linearGradient>
        <linearGradient
          id={gradB}
          x1="4.96183"
          y1="20.9927"
          x2="10.9611"
          y2="22.4857"
          gradientUnits="userSpaceOnUse"
        >
          <stop stopColor="#10A5FA" />
          <stop offset="1" stopColor="#036EFE" />
        </linearGradient>
        <linearGradient
          id={gradC}
          x1="3.91005"
          y1="0"
          x2="3.91005"
          y2="25.574"
          gradientUnits="userSpaceOnUse"
        >
          <stop stopColor="#39E6F6" />
          <stop offset="1" stopColor="#06C8FB" />
        </linearGradient>
      </defs>
    </svg>
  );
}
