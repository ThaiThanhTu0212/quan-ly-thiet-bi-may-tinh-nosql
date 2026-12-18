import PCBuilder from '@/components/PCBuilder';

export default function BuildPage({ searchParams }: { searchParams: { share?: string | string[]; pick?: string | string[] } }) {
  const code = typeof searchParams.share === 'string' ? searchParams.share : '';
  const pick = typeof searchParams.pick === 'string' && searchParams.pick.length <= 64 ? searchParams.pick : '';
  return <PCBuilder shareCode={code} pickSku={pick} />;
}
