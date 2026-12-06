import * as DialogPrimitive from '@radix-ui/react-dialog';
import {Slot} from '@radix-ui/react-slot';
import {cva,type VariantProps} from 'class-variance-authority';
import {clsx,type ClassValue} from 'clsx';
import {twMerge} from 'tailwind-merge';
import {forwardRef,type ButtonHTMLAttributes,type ReactNode} from 'react';
import {X,Radar,LoaderCircle} from 'lucide-react';
import {motion,useReducedMotion} from 'framer-motion';
export const cn=(...inputs:ClassValue[])=>twMerge(clsx(inputs));
const variants=cva('button',{variants:{variant:{default:'primary',secondary:'secondary',ghost:'ghost',danger:'danger'}},defaultVariants:{variant:'default'}});
export const Button=forwardRef<HTMLButtonElement,ButtonHTMLAttributes<HTMLButtonElement>&VariantProps<typeof variants>&{asChild?:boolean}>(({className,variant,asChild,...props},ref)=>{const Comp=asChild?Slot:'button';return <Comp ref={ref} className={cn(variants({variant}),className)} {...props}/>});
export function Modal({open,onClose,title,children,drawer=false}:{open:boolean;onClose:()=>void;title:string;children:ReactNode;drawer?:boolean}){
 return <DialogPrimitive.Root open={open} onOpenChange={v=>!v&&onClose()}><DialogPrimitive.Portal><DialogPrimitive.Overlay className="overlay"/><DialogPrimitive.Content className={drawer?'modal drawer':'modal'} aria-describedby={undefined}><header className="modal-head"><DialogPrimitive.Title>{title}</DialogPrimitive.Title><DialogPrimitive.Close asChild><Button variant="ghost" aria-label="Close dialog"><X size={20}/></Button></DialogPrimitive.Close></header>{children}</DialogPrimitive.Content></DialogPrimitive.Portal></DialogPrimitive.Root>
}
export function Card({children,className='',delay=0}:{children:ReactNode;className?:string;delay?:number}){const reduced=useReducedMotion();return <motion.section className={'card '+className} initial={reduced?false:{opacity:0,y:10}} animate={{opacity:1,y:0}} transition={{duration:.3,delay}}>{children}</motion.section>}
export function Empty({title='Your next opportunity starts here',text='Connect a Telegram job channel or add a posting to start building your personalized feed.',action}:{title?:string;text?:string;action?:ReactNode}){return <div className="empty"><div className="empty-icon"><Radar size={30}/></div><h3>{title}</h3><p>{text}</p>{action}</div>}
export function Loading(){return <div className="loading" role="status"><LoaderCircle className="spin" size={22}/><span>Loading your workspace…</span></div>}
export function Badge({children,tone='neutral'}:{children:ReactNode;tone?:string}){return <span className={'badge '+tone}>{children}</span>}
export function Field({label,children}:{label:string;children:ReactNode}){return <label className="field"><span>{label}</span>{children}</label>}

