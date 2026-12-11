/** Present the enabled API mode without implying unsupported speeds or services. */
export function fulfilmentLabel(mode:string):string {
 switch(mode){
  case 'saver': return 'Saver delivery';
  case 'express': return 'Express delivery';
  case 'scheduled': return 'Scheduled delivery';
  default: return mode.replaceAll('_',' ').replace(/^./,letter=>letter.toUpperCase());
 }
}
