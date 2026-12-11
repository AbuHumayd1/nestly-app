// Derive square, opaque installation artwork from the approved full wordmark.
import sharp from 'sharp';
import {mkdir} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('../public/',import.meta.url));
const source=root+'brand/nestly-logo.png';
await mkdir(root+'icons',{recursive:true});
for(const [name,size,ratio] of [['wordmark-192',192,.84],['wordmark-512',512,.84],['wordmark-apple',180,.84],['wordmark-maskable',512,.72]]){
 const image=await sharp(source).trim().resize({width:Math.floor(size*ratio),height:Math.floor(size*ratio),fit:'inside'}).png().toBuffer();
 await sharp({create:{width:size,height:size,channels:4,background:'#FAF6F0'}}).composite([{input:image,gravity:'centre'}]).removeAlpha().png().toFile(root+'icons/'+name+'.png');
}
