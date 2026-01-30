import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';

export const HelloWorld: React.FC<{
    title: string;
    subtitle: string;
    color: string;
}> = ({ title, subtitle, color }) => {
    const frame = useCurrentFrame();
    const { fps } = useVideoConfig();

    const opacity = Math.min(1, frame / 30);

    return (
        <AbsoluteFill style={{ backgroundColor: 'white', justifyContent: 'center', alignItems: 'center' }}>
            <div style={{ opacity, textAlign: 'center' }}>
                <h1 style={{ fontSize: 100, color: color }}>{title}</h1>
                <h2 style={{ fontSize: 50 }}>{subtitle}</h2>
            </div>
        </AbsoluteFill>
    );
};
