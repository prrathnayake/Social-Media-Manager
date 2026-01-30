import { registerRoot, Composition } from 'remotion';
import { HelloWorld } from './Composition';

export const RemotionRoot: React.FC = () => {
    return (
        <>
            <Composition
                id="HelloWorld"
                component={HelloWorld}
                durationInFrames={150}
                fps={30}
                width={1920}
                height={1080}
                defaultProps={{
                    title: 'Welcome to Remotion',
                    subtitle: 'Edit src/Composition.tsx to change this video.',
                    color: '#0b84f3'
                }}
            />
        </>
    );
};

registerRoot(RemotionRoot);
